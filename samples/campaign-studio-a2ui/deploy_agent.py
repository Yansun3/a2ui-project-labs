# Copyright 2024 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""ADK multi-agent orchestrator, `a2ui-adk`/`a2ui-a2a` wiring, and Express DSL helpers."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Callable, Mapping, Sequence
import dataclasses
import functools
import json
import os
from pathlib import Path
from typing import Any, Optional

from a2a import types as a2a_types
from a2ui.a2a import (
    A2UI_MIME_TYPE,
    create_a2ui_parts,
    get_a2ui_agent_extension,
    get_a2ui_messages,
    is_a2ui_part,
    renderer_capabilities_from_message,
)
from a2ui.adk import (
    A2uiEventConverter,
    A2uiInstruction,
    A2uiProcessorStore,
    SendA2uiToClientToolset,
)
from a2ui.catalog_transformers import ComponentPruningTransformer
from a2ui.core import A2uiCatalogError, A2uiValidationError, CatalogApi
from a2ui.core.schema import AgentToRendererMessage
from a2ui.inference_formats import ExpressFormatFactory, to_message_models
from a2ui.parser import A2uiPart, TextPart, to_message_dicts
from a2ui.processor import A2uiRequestProcessor
from a2ui.utils import (
    RendererState,
    read_renderer_capabilities,
    resolve_catalogs,
    validate_payload,
)
from google import genai
from google.adk import agents as adk_agents
from google.adk.a2a.executor.a2a_agent_executor import (
    A2aAgentExecutor,
    A2aAgentExecutorConfig,
)
from google.adk.runners import Runner
from google.genai import types as genai_types

import a2ui_macros

PACKAGE_DIR = Path(__file__).resolve().parent
AGENT_CARD_PATH = PACKAGE_DIR / "config" / "agent_card.json"

A2UI_PROTOCOL_VERSION = a2ui_macros.A2UI_PROTOCOL_VERSION
COMPOSITE_CATALOG_ID = a2ui_macros.COMPOSITE_CATALOG_ID

ALLOWED_EXPRESS_MESSAGES: tuple[str, ...] = (
    "createSurface",
    "updateComponents",
    "updateDataModel",
    "deleteSurface",
)

# Strictly outbound agent-to-renderer A2UI v1.0 message envelopes.
# Renderer-to-agent envelopes (action, error, callAgentFunction,
# rendererFunctionResponse) are deliberately excluded and rejected.
AGENT_TO_RENDERER_ENVELOPE_KEYS = frozenset({
    "createSurface",
    "updateComponents",
    "updateDataModel",
    "deleteSurface",
    "callRendererFunction",
    "agentFunctionResponse",
})

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
FALLBACK_GEMINI_MODEL = "gemini-2.5-flash-lite"


# ---------------------------------------------------------------------------
# Per-turn A2UI v1.0 A2A capability negotiation via `a2ui.a2a` & `a2ui.utils`
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class TurnA2uiCapabilities:
    """Per-turn renderer capability state resolved with official SDK helpers."""

    can_emit_a2ui: bool
    supported_catalog_ids: tuple[str, ...]
    renderer_data_model: Mapping[str, Any]
    raw_capabilities: Optional[Mapping[str, Any]] = None
    reason: str = ""


def negotiate_a2ui_capabilities(
    source: Optional[Mapping[str, Any] | a2a_types.Message],
) -> TurnA2uiCapabilities:
    """Resolves per-turn v1.0 capabilities from an A2A `Message` or metadata dict.

    Delegates strictly to `a2ui.a2a.renderer_capabilities_from_message` /
    `a2ui.utils.read_renderer_capabilities` and `a2ui.utils.resolve_catalogs`.
    Returns `can_emit_a2ui=False` whenever `"1.0"` capabilities or the composite
    catalog are absent for the turn.
    """
    metadata: Mapping[str, Any] = {}
    raw_caps: Optional[dict[str, Any]] = None
    try:
        if isinstance(source, a2a_types.Message):
            metadata = source.metadata or {}
            raw_caps = renderer_capabilities_from_message(
                source, version=A2UI_PROTOCOL_VERSION
            )
        elif isinstance(source, Mapping):
            metadata = source
            raw_caps = read_renderer_capabilities(source, version=A2UI_PROTOCOL_VERSION)
        else:
            return TurnA2uiCapabilities(
                can_emit_a2ui=False,
                supported_catalog_ids=(),
                renderer_data_model={},
                reason="Missing per-turn A2A message or metadata.",
            )
    except (A2uiCatalogError, ValueError) as err:
        raw_data_model = (
            metadata.get("a2uiRendererDataModel")
            if isinstance(metadata, Mapping)
            else None
        )
        return TurnA2uiCapabilities(
            can_emit_a2ui=False,
            supported_catalog_ids=(),
            renderer_data_model=(
                raw_data_model if isinstance(raw_data_model, Mapping) else {}
            ),
            reason=str(err),
        )

    raw_data_model = metadata.get("a2uiRendererDataModel")
    data_model: Mapping[str, Any] = (
        raw_data_model if isinstance(raw_data_model, Mapping) else {}
    )

    if not raw_caps:
        return TurnA2uiCapabilities(
            can_emit_a2ui=False,
            supported_catalog_ids=(),
            renderer_data_model=data_model,
            reason=(
                f"a2uiRendererCapabilities has no '{A2UI_PROTOCOL_VERSION}' entry for"
                " this turn."
            ),
        )

    v1_entry = raw_caps.get(A2UI_PROTOCOL_VERSION, {})
    advertised = tuple(
        cid
        for cid in (
            v1_entry.get("supportedCatalogIds", [])
            if isinstance(v1_entry, Mapping)
            else []
        )
        if isinstance(cid, str) and cid
    )

    try:
        resolved = resolve_catalogs(
            [a2ui_macros.get_base_catalog_config()],
            raw_caps,
            accepts_inline_catalogs=False,
        )
    except (A2uiCatalogError, ValueError) as err:
        return TurnA2uiCapabilities(
            can_emit_a2ui=False,
            supported_catalog_ids=advertised,
            renderer_data_model=data_model,
            raw_capabilities=raw_caps,
            reason=str(err),
        )

    if not resolved:
        return TurnA2uiCapabilities(
            can_emit_a2ui=False,
            supported_catalog_ids=advertised,
            renderer_data_model=data_model,
            raw_capabilities=raw_caps,
            reason=f"Required catalog '{COMPOSITE_CATALOG_ID}' not supported.",
        )

    return TurnA2uiCapabilities(
        can_emit_a2ui=True,
        supported_catalog_ids=advertised,
        renderer_data_model=data_model,
        raw_capabilities=raw_caps,
    )


# ---------------------------------------------------------------------------
# Official `A2uiRequestProcessor` + `ExpressFormatFactory`
# ---------------------------------------------------------------------------


_ALLOWED_INFERENCE_PRIMITIVES = frozenset({
    "MaterialText",
    "MaterialColumn",
    "MaterialRow",
    "MaterialCard",
    "MaterialButton",
    "MaterialDivider",
})


@functools.lru_cache(maxsize=1)
def get_pruned_inference_catalog() -> CatalogApi:
    """Returns the inference catalog pruned to the 10 macros plus core primitives.

    Trims prompt size by ~68% for Express DSL inference while transport lowering
    still validates against the full unpruned base catalog.
    """
    allowed = sorted(set(a2ui_macros.MACRO_NAMES) | _ALLOWED_INFERENCE_PRIMITIVES)
    return ComponentPruningTransformer(allowed).transform(
        a2ui_macros.get_inference_catalog()
    )


def create_request_processor(
    *,
    surface_id: str = "main",
    state: Optional[RendererState] = None,
    use_macros: bool = True,
) -> A2uiRequestProcessor:
    """Creates an `A2uiRequestProcessor` configured with `ExpressFormatFactory`."""
    catalog = (
        get_pruned_inference_catalog()
        if use_macros
        else a2ui_macros.load_base_catalog()
    )
    return A2uiRequestProcessor(
        [catalog],
        format_factory=ExpressFormatFactory(
            surface_id=surface_id,
            allowed_messages=list(ALLOWED_EXPRESS_MESSAGES),
            version=A2UI_PROTOCOL_VERSION,
        ),
        state=state,
    )


def configure_session_a2ui_processor(
    processors: A2uiProcessorStore,
    session_id: str,
    source: Optional[Mapping[str, Any] | a2a_types.Message],
    *,
    surface_id: str = "main",
    state: Optional[RendererState] = None,
) -> TurnA2uiCapabilities:
    """Populates or clears `A2uiProcessorStore` strictly for the current turn."""
    caps = negotiate_a2ui_capabilities(source)
    if caps.can_emit_a2ui:
        processors.set(
            session_id,
            create_request_processor(
                surface_id=surface_id, state=state, use_macros=True
            ),
        )
    else:
        processors.set(session_id, None)
    return caps


def decompile_to_express(
    messages: Sequence[Mapping[str, Any]],
    *,
    surface_id: str = "main",
    use_macros: bool = True,
) -> str:
    """Decompiles A2UI v1.0 wire or macro messages into Express DSL notation."""
    processor = create_request_processor(surface_id=surface_id, use_macros=use_macros)
    models: list[AgentToRendererMessage] = to_message_models(list(messages))
    return processor.parser.decompile(models)


# ---------------------------------------------------------------------------
# Strict v1.0 transport validation via `validate_payload` / `RendererState`
# ---------------------------------------------------------------------------


_COMMON_COMPONENT_KEYS = frozenset({
    "id",
    "component",
    "weight",
    "style",
    "@catalogId",
    "@accessibility",
    "@metadata",
})


@functools.lru_cache(maxsize=1)
def _allowed_component_props() -> dict[str, frozenset[str]]:
    """Builds exact allowed property keys per catalog component for strict checks.

    Required because the bundled Gemini Enterprise composite catalog primitives
    omit `unevaluatedProperties: false`.
    """
    raw = json.loads(a2ui_macros.CATALOG_PATH.read_text(encoding="utf-8"))
    defs = raw.get("$defs", {})

    def _collect(node: Any) -> set[str]:
        if not isinstance(node, Mapping):
            return set()
        keys = set(node.get("properties", {}).keys())
        ref = node.get("$ref")
        if isinstance(ref, str):
            if ref.startswith("#/$defs/"):
                keys.update(_collect(defs.get(ref.split("/", 2)[2])))
            elif ref.endswith("/Checkable"):
                keys.add("@checks")
        for sub in node.get("allOf", ()):
            keys.update(_collect(sub))
        return keys

    return {
        name: frozenset(_collect(spec) | _COMMON_COMPONENT_KEYS)
        for name, spec in raw.get("components", {}).items()
    }


def _check_unknown_component_props(components: Sequence[Any], msg_index: int) -> None:
    allowed_map = _allowed_component_props()
    for comp in components:
        if not isinstance(comp, Mapping):
            continue
        comp_type = comp.get("component")
        if isinstance(comp_type, str) and comp_type in allowed_map:
            unknown = sorted(set(comp.keys()) - allowed_map[comp_type])
            if unknown:
                raise A2uiValidationError(
                    f"Message {msg_index}: component '{comp_type}'"
                    f" (id={comp.get('id')!r}) has unknown properties: {unknown}."
                )


def validate_a2ui_payload(
    messages: Sequence[Mapping[str, Any]],
    *,
    active_surface_ids: Optional[set[str]] = None,
    state: Optional[RendererState] = None,
) -> list[dict[str, Any]]:
    """Strictly validates outbound A2UI v1.0 transport messages via the official SDK.

    Supports both full-surface turns and incremental non-root `updateComponents`
    / `updateDataModel` follow-ups on `active_surface_ids` (using
    `a2ui.utils.validate_payload(..., surface_catalog_ids=...)` or a stateful
    per-session `RendererState`).
    """
    if not isinstance(messages, Sequence) or isinstance(messages, (str, bytes)):
        raise A2uiValidationError("A2UI payload must be a list of message dicts.")
    if not messages:
        raise A2uiValidationError("A2UI payload must contain at least one message.")

    known_surfaces = set(active_surface_ids or set())
    if state is not None:
        known_surfaces.update(state.surface_ids)

    normalized: list[dict[str, Any]] = []
    for idx, raw_msg in enumerate(messages):
        if not isinstance(raw_msg, Mapping):
            raise A2uiValidationError(f"Message {idx} must be a JSON object.")
        msg = dict(raw_msg)
        if msg.get("version") != A2UI_PROTOCOL_VERSION:
            raise A2uiValidationError(
                f"Message {idx} must declare version='{A2UI_PROTOCOL_VERSION}', "
                f"got {msg.get('version')!r}."
            )
        body_keys = set(msg.keys()) - {"version"}
        if len(body_keys) != 1:
            raise A2uiValidationError(
                f"Message {idx} must have exactly one envelope key, got"
                f" {sorted(body_keys)}."
            )
        envelope_key = next(iter(body_keys))
        if envelope_key not in AGENT_TO_RENDERER_ENVELOPE_KEYS:
            raise A2uiValidationError(
                f"Message {idx} uses disallowed or renderer-only envelope "
                f"'{envelope_key}'."
            )
        if envelope_key == "createSurface":
            body = msg["createSurface"]
            sid = body.get("surfaceId") if isinstance(body, Mapping) else None
            if isinstance(sid, str) and sid in known_surfaces:
                raise A2uiValidationError(
                    f"Message {idx}: surfaceId '{sid}' is already active; emit"
                    " deleteSurface first or update in place with updateComponents."
                )
            if isinstance(sid, str):
                known_surfaces.add(sid)
            if isinstance(body, Mapping) and isinstance(body.get("components"), list):
                _check_unknown_component_props(body["components"], idx)
        elif envelope_key == "updateComponents":
            body = msg["updateComponents"]
            if isinstance(body, Mapping) and isinstance(body.get("components"), list):
                _check_unknown_component_props(body["components"], idx)
        elif envelope_key == "deleteSurface":
            body = msg["deleteSurface"]
            sid = body.get("surfaceId") if isinstance(body, Mapping) else None
            if isinstance(sid, str):
                known_surfaces.discard(sid)
        normalized.append(msg)

    base_catalog = a2ui_macros.load_base_catalog()
    if state is not None:
        with state.transaction():
            touched = state.apply(normalized)
            state.check_topology(touched)
    else:
        surface_catalogs = (
            {sid: COMPOSITE_CATALOG_ID for sid in active_surface_ids}
            if active_surface_ids
            else None
        )
        validate_payload(
            [base_catalog],
            normalized,
            surface_catalog_ids=surface_catalogs,
        )
    return normalized


def lower_and_validate_messages(
    messages: Sequence[Mapping[str, Any]],
    *,
    active_surface_ids: Optional[set[str]] = None,
    state: Optional[RendererState] = None,
) -> list[dict[str, Any]]:
    """Expands macro messages to v1.0 primitives and validates strictly."""
    lowered = a2ui_macros.expand_macro_messages(messages)
    return validate_a2ui_payload(
        lowered, active_surface_ids=active_surface_ids, state=state
    )


# ---------------------------------------------------------------------------
# Macro-lowering A2A event converter & ADK orchestrator (`a2ui-adk` + `a2ui-a2a`)
# ---------------------------------------------------------------------------


def lower_a2ui_parts(parts: Sequence[a2a_types.Part]) -> list[a2a_types.Part]:
    """Lowers macro payloads inside A2UI `DataPart`s to validated v1.0 primitives."""
    out: list[a2a_types.Part] = []
    batch: list[a2a_types.Part] = []

    def _flush() -> None:
        if not batch:
            return
        raw_messages = get_a2ui_messages(batch)
        batch.clear()
        if not raw_messages:
            return
        lowered = a2ui_macros.expand_macro_messages(raw_messages)
        validate_a2ui_payload(lowered)
        out.extend(create_a2ui_parts(lowered, version=A2UI_PROTOCOL_VERSION))

    for part in parts:
        if is_a2ui_part(part):
            batch.append(part)
        else:
            _flush()
            out.append(part)
    _flush()
    return out


class MacroLoweringEventConverter(A2uiEventConverter):
    """`A2uiEventConverter` subclass that lowers macro `DataPart`s to wire primitives."""

    def __call__(self, *args: Any, **kwargs: Any) -> list[Any]:
        events = super().__call__(*args, **kwargs)
        for event in events:
            _lower_event_parts(event)
        return events


def _lower_event_parts(event: Any) -> None:
    """Replaces macro A2UI parts in-place across A2A message/status/artifact events."""
    if getattr(event, "parts", None):
        event.parts = lower_a2ui_parts(event.parts)
    msg = getattr(event, "message", None)
    if msg is not None and getattr(msg, "parts", None):
        msg.parts = lower_a2ui_parts(msg.parts)
    status = getattr(event, "status", None)
    status_msg = getattr(status, "message", None) if status is not None else None
    if status_msg is not None and getattr(status_msg, "parts", None):
        status_msg.parts = lower_a2ui_parts(status_msg.parts)
    artifact = getattr(event, "artifact", None)
    if artifact is not None and getattr(artifact, "parts", None):
        artifact.parts = lower_a2ui_parts(artifact.parts)
    for item in getattr(event, "artifacts", None) or ():
        if getattr(item, "parts", None):
            item.parts = lower_a2ui_parts(item.parts)


_SPECIALIST_SPECS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "TrendDiscoveryAgent",
        "Discovers cultural trends and authors grounded deep-dive analyses.",
        ("TopTrendsBoard", "TrendExplanationCanvas", "TrendInsightCard"),
    ),
    (
        "PersonaResearcher",
        "Builds target audience persona segments and messaging hooks.",
        ("PersonaInsightsCard",),
    ),
    (
        "BriefStrategist",
        "Synthesizes Master Campaign Briefs and executive overview boards.",
        ("CreativeBriefCard", "CampaignOverviewBoard", "CampaignStudioShell"),
    ),
    (
        "AssetGenerator",
        "Generates multi-aspect-ratio ad variants and localized copy.",
        ("AssetStudioCanvas", "AssetApprovalCard"),
    ),
    (
        "AssetReviewer",
        "Runs brand, legal, and quality compliance audits and remixes.",
        ("AssetStudioCanvas", "AssetApprovalCard"),
    ),
    (
        "CampaignOptimizer",
        "Builds Marketing Mix Modeling (MMM) budget and ROAS optimization panels.",
        ("CampaignOptimizationPanel", "CampaignStudioShell"),
    ),
)


def create_marketing_orchestrator(
    model: str = DEFAULT_GEMINI_MODEL,
    *,
    processor_store: Optional[A2uiProcessorStore] = None,
) -> adk_agents.LlmAgent:
    """Creates the ADK orchestrator wired via `sub_agents` + `SendA2uiToClientToolset`.

    Each specialist receives:
    1. Official `SendA2uiToClientToolset` backed by `A2uiProcessorStore` (automatically
       enabled/disabled per turn without echoing expanded primitives back to the LLM).
    2. Official `A2uiInstruction` provider (avoids ADK `{state}` brace collisions with
       Express DSL and `formatString` `${/path}` interpolation).
    3. Direct ADK `sub_agents` transfer (never `AgentTool`).
    """
    store = processor_store if processor_store is not None else A2uiProcessorStore()
    toolset = SendA2uiToClientToolset(
        a2ui_enabled=store.is_enabled,
        a2ui_processor=store.get,
    )
    specialists: list[adk_agents.BaseAgent] = []

    for name, role_desc, macro_names in _SPECIALIST_SPECS:
        preferred = ", ".join(macro_names)
        base_prompt = (
            f"You are {name}. {role_desc}\n\n"
            f"Preferred macros for your domain: {preferred}.\n"
            "Rules:\n"
            "- Prefer compact 1-node macros in Express DSL over raw primitives.\n"
            "- Set `sendDataModel: true` and emit initial `updateDataModel` values for"
            " interactive `@path` controls.\n"
            "- Never reuse an active `surfaceId` with `createSurface`; update in place"
            " via `updateComponents` / `updateDataModel`, or delete the surface first."
        )
        fallback_prompt = (
            f"You are {name}. {role_desc} A2UI is disabled for this turn; reply in"
            " concise plain text without emitting UI payloads."
        )
        specialists.append(
            adk_agents.LlmAgent(
                name=name,
                model=model,
                description=role_desc,
                instruction=A2uiInstruction(
                    base_prompt,
                    a2ui_processor=store.get,
                    a2ui_enabled=store.is_enabled,
                    fallback_instruction=fallback_prompt,
                ),
                tools=[toolset],
            )
        )

    return adk_agents.LlmAgent(
        name="MarketingOrchestrator",
        model=model,
        description=(
            "Routes marketing requests across trend discovery, persona research, "
            "briefing, creative generation, compliance review, and MMM optimization."
        ),
        instruction=(
            "You are the Marketing Campaign Studio orchestrator. Transfer each request"
            " to the most appropriate specialist sub-agent. When A2UI is not active for"
            " the turn, respond in concise plain text."
        ),
        sub_agents=specialists,
    )


def build_a2a_executor(
    runner: Runner,
    processor_store: A2uiProcessorStore,
) -> A2aAgentExecutor:
    """Builds an ADK `A2aAgentExecutor` with macro-lowering `A2uiEventConverter`."""
    return A2aAgentExecutor(
        runner=runner,
        config=A2aAgentExecutorConfig(
            event_converter=MacroLoweringEventConverter(
                a2ui_processor=processor_store.get
            )
        ),
    )


# ---------------------------------------------------------------------------
# Live Gemini helper using Express DSL + async `client.aio` + bounded timeout
# ---------------------------------------------------------------------------


def _is_model_unavailable_error(err: Exception) -> bool:
    """Returns True only for explicit HTTP 404 / model-not-found errors."""
    status = getattr(err, "code", None) or getattr(err, "status_code", None)
    if status == 404:
        return True
    text = str(err).lower()
    return "404" in text and ("not found" in text or "not supported" in text)


async def generate_macro_with_gemini(
    prompt: str,
    target_macro: str,
    *,
    surface_id: str = "main",
    model: str = DEFAULT_GEMINI_MODEL,
    fallback_model: Optional[str] = FALLBACK_GEMINI_MODEL,
    timeout_sec: float = 25.0,
    client_factory: Optional[Callable[[], Any]] = None,
) -> tuple[dict[str, Any], str]:
    """Generates A2UI v1.0 macro messages via Gemini using the Express DSL format.

    Uses `A2uiRequestProcessor` + `ExpressFormatFactory` (no `response_mime_type`
    JSON mode) and the async GenAI client (`client.aio`) with an explicit HTTP
    timeout so timed-out requests cancel cleanly without hanging shutdown.
    Fallback is capped at 1 secondary model and ONLY on HTTP `404`.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if client_factory is None and not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set.")

    client = (
        client_factory()
        if client_factory
        else genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=int(timeout_sec * 1000)),
        )
    )
    processor = create_request_processor(surface_id=surface_id, use_macros=True)
    system_instruction = (
        "Provide a concise 1-2 sentence reply followed by an A2UI v1.0 Express block"
        f" that emits a `{target_macro}` macro with `id: root` on surface"
        f" `{surface_id}` (with `sendDataModel: true` and initial data model values"
        f" for interactive `@path` controls).\n\n{processor.prompt_snippet}"
    )

    candidates = [model]
    if fallback_model and fallback_model != model:
        candidates.append(fallback_model)

    last_error: Optional[Exception] = None
    try:
        for idx, candidate in enumerate(candidates):
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=candidate,
                        contents=prompt,
                        config=genai_types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            temperature=0.4,
                        ),
                    ),
                    timeout=timeout_sec,
                )
                raw_text = getattr(response, "text", "") or ""
                parts = processor.parse_response(raw_text)
                text_chunks = [
                    part.text.strip()
                    for part in parts
                    if isinstance(part, TextPart) and part.text.strip()
                ]
                a2ui_models = [
                    msg
                    for part in parts
                    if isinstance(part, A2uiPart)
                    for msg in part.a2ui
                ]
                if not a2ui_models:
                    raise A2uiValidationError(
                        "Model response contained no valid A2UI v1.0 Express block."
                    )
                macro_messages = to_message_dicts(a2ui_models)
                return {
                    "reply": " ".join(text_chunks),
                    "express_dsl": raw_text,
                    "macro_messages": macro_messages,
                }, candidate
            except Exception as err:
                last_error = err
                if (
                    idx == 0
                    and len(candidates) > 1
                    and _is_model_unavailable_error(err)
                ):
                    continue
                raise

        assert last_error is not None
        raise last_error
    finally:
        aio_client = getattr(client, "aio", None)
        aclose = getattr(aio_client, "aclose", None)
        if callable(aclose):
            await aclose()


# ---------------------------------------------------------------------------
# A2A AgentCard & dry-run spec (`get_a2ui_agent_extension`)
# ---------------------------------------------------------------------------


def load_agent_card_config() -> dict[str, Any]:
    """Loads `config/agent_card.json` (single source of truth for A2A metadata)."""
    return json.loads(AGENT_CARD_PATH.read_text(encoding="utf-8"))


def build_agent_card(
    *,
    name: Optional[str] = None,
    description: Optional[str] = None,
    url: str = "http://127.0.0.1:8895",
) -> dict[str, Any]:
    """Builds the A2A `AgentCard` dict using `a2ui.a2a.get_a2ui_agent_extension`."""
    cfg = load_agent_card_config()
    extension = get_a2ui_agent_extension(
        version=A2UI_PROTOCOL_VERSION,
        accepts_inline_catalogs=False,
        supported_catalog_ids=[COMPOSITE_CATALOG_ID],
    )
    ext_dict = extension.model_dump(by_alias=True, exclude_none=True)
    ext_params = dict(ext_dict.get("params") or {})
    ext_params.setdefault("acceptsInlineCatalogs", False)
    ext_dict["params"] = ext_params

    card = a2a_types.AgentCard(
        name=name or cfg["name"],
        description=description or cfg["description"],
        version=cfg.get("version", "1.0.0"),
        url=url,
        capabilities=a2a_types.AgentCapabilities(
            streaming=True,
            extensions=[a2a_types.AgentExtension.model_validate(ext_dict)],
        ),
        defaultInputModes=cfg.get("default_input_modes", ["text/plain"]),
        defaultOutputModes=cfg.get(
            "default_output_modes", ["text/plain", A2UI_MIME_TYPE]
        ),
        skills=[
            a2a_types.AgentSkill(
                id="campaign-studio-a2ui",
                name="Campaign Studio & Asset Studio (A2UI v1.0 Macros)",
                description=(
                    "Trend discovery, personas, campaign briefs, multi-ratio ad "
                    "assets with compliance review, and MMM optimization."
                ),
                tags=["marketing", "a2ui", "v1.0", "macros", "express"],
            )
        ],
    )
    return card.model_dump(by_alias=True, exclude_none=True)


def build_deployment_spec(
    *,
    model: str = DEFAULT_GEMINI_MODEL,
) -> dict[str, Any]:
    """Builds a validated offline dry-run spec for the ADK/A2A orchestrator."""
    store = A2uiProcessorStore()
    orchestrator = create_marketing_orchestrator(model=model, processor_store=store)
    return {
        "agent_name": orchestrator.name,
        "sub_agents": [sub.name for sub in orchestrator.sub_agents],
        "model": model,
        "protocol_version": A2UI_PROTOCOL_VERSION,
        "inference_format": "express",
        "catalog_id": COMPOSITE_CATALOG_ID,
        "catalog_bundled_path": str(a2ui_macros.CATALOG_PATH.name),
        "registered_macros": sorted(a2ui_macros.MACRO_NAMES),
        "agent_card": build_agent_card(),
    }


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        description="Inspect or dry-run the Campaign Studio A2UI v1.0 ADK/A2A agent."
    )
    parser.add_argument(
        "--dry_run",
        action="store_true",
        help="Print the validated AgentCard & orchestrator spec and exit.",
    )
    parser.add_argument("--model", default=DEFAULT_GEMINI_MODEL, help="Gemini model ID")
    args = parser.parse_args(argv)

    spec = build_deployment_spec(model=args.model)
    if args.dry_run:
        print(json.dumps(spec, indent=2))
        return
    print(
        "Use --dry_run to inspect the validated AgentCard & ADK orchestrator spec, "
        "or run `uv run python interactive_demo.py` to launch the local preview."
    )


if __name__ == "__main__":
    main()
