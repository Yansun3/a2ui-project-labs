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

"""ADK multi-agent orchestrator, strict A2UI v1.0 validator, and deployment helper."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Callable, Mapping, Sequence
import dataclasses
import functools
import json
import os
from pathlib import Path
import time
from typing import Any, Optional
import urllib.parse

from a2ui.core import (
    A2uiValidationError,
    PayloadValidator,
    STRICT_VALIDATION,
    get_agent_to_renderer_schema_map,
    get_common_types_schema_map,
)
from a2ui.core.validation import SchemaValidator
from a2ui.utils import RendererState
from google.adk import agents as adk_agents
from google.adk.tools import FunctionTool, ToolContext
from google import genai
from google.genai import types as genai_types
import referencing
import referencing.jsonschema

import a2ui_macros

PACKAGE_DIR = Path(__file__).resolve().parent
AGENT_CARD_PATH = PACKAGE_DIR / "config" / "agent_card.json"
SKILL_MD_PATH = PACKAGE_DIR / "skills" / "campaign-studio-a2ui" / "SKILL.md"

A2UI_PROTOCOL_VERSION = a2ui_macros.A2UI_PROTOCOL_VERSION
A2UI_MIME_TYPE = "application/a2ui+json"
A2UI_V1_EXTENSION_URI = "https://a2ui.org/a2a-extension/a2ui/v1.0"
COMPOSITE_CATALOG_ID = a2ui_macros.COMPOSITE_CATALOG_ID
TURN_METADATA_STATE_KEY = "a2ui_turn_metadata"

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
DEFAULT_IMAGE_MODEL = "imagen-3.0-generate-002"
DEFAULT_VEO_MODEL = "veo-2.0-generate-001"
ALLOWED_VIDEO_DOMAINS = ("youtube.com", "youtu.be", "tiktok.com", "vimeo.com")


# ---------------------------------------------------------------------------
# Strict URL and hostname validation
# ---------------------------------------------------------------------------


def _host_matches_domain(hostname: str, domain: str) -> bool:
    """Matches exact host or strict subdomain (rejects `evil-youtube.com`)."""
    normalized_host = hostname.lower().rstrip(".")
    normalized_domain = domain.lower().lstrip(".")
    return normalized_host == normalized_domain or normalized_host.endswith(
        f".{normalized_domain}"
    )


def is_safe_http_url(url: str) -> bool:
    """Returns True only for well-formed `http` or `https` URLs with a hostname."""
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urllib.parse.urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)


def is_grounded_deep_url(url: str) -> bool:
    """Checks that a citation URL is `http`/`https` and not a bare homepage/search stub."""
    if not is_safe_http_url(url):
        return False
    parsed = urllib.parse.urlparse(url.strip())
    hostname = parsed.hostname or ""
    path = (parsed.path or "").strip("/")
    if not path:
        return False
    if _host_matches_domain(hostname, "google.com") and path.startswith("search"):
        return False
    return True


def is_exact_video_url(url: str) -> bool:
    """Checks that a video URL belongs to a known video host and targets a specific video."""
    if not is_safe_http_url(url):
        return False
    parsed = urllib.parse.urlparse(url.strip())
    hostname = parsed.hostname or ""
    if not any(_host_matches_domain(hostname, d) for d in ALLOWED_VIDEO_DOMAINS):
        return False
    path = parsed.path or ""
    if _host_matches_domain(hostname, "youtube.com"):
        if path == "/watch":
            return bool(urllib.parse.parse_qs(parsed.query).get("v"))
        return path.startswith(("/shorts/", "/embed/")) and len(path.split("/")) >= 3
    if _host_matches_domain(hostname, "youtu.be"):
        return bool(path.strip("/"))
    return bool(path.strip("/"))


# ---------------------------------------------------------------------------
# Per-turn A2UI v1.0 A2A capability negotiation (no shared /tmp files)
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class TurnA2uiCapabilities:
    """Per-turn renderer capability state extracted from A2A message metadata."""

    can_emit_a2ui: bool
    supported_catalog_ids: tuple[str, ...]
    renderer_data_model: Mapping[str, Any]
    reason: str = ""


def negotiate_a2ui_capabilities(
    message_metadata: Optional[Mapping[str, Any]],
    *,
    required_catalog_id: str = COMPOSITE_CATALOG_ID,
) -> TurnA2uiCapabilities:
    """Reads per-turn `a2uiRendererCapabilities` / `a2uiRendererDataModel` metadata.

    Per the A2UI v1.0 A2A extension specification, agents MUST NOT emit
    `application/a2ui+json` when `a2uiRendererCapabilities` is absent for the turn.
    """
    if not isinstance(message_metadata, Mapping):
        return TurnA2uiCapabilities(
            can_emit_a2ui=False,
            supported_catalog_ids=(),
            renderer_data_model={},
            reason="Missing per-turn message metadata.",
        )

    raw_caps = message_metadata.get("a2uiRendererCapabilities")
    if not isinstance(raw_caps, Mapping):
        return TurnA2uiCapabilities(
            can_emit_a2ui=False,
            supported_catalog_ids=(),
            renderer_data_model={},
            reason="a2uiRendererCapabilities absent for this turn.",
        )

    raw_data_model = message_metadata.get("a2uiRendererDataModel")
    data_model: Mapping[str, Any] = (
        raw_data_model if isinstance(raw_data_model, Mapping) else {}
    )

    v1_caps = raw_caps.get(A2UI_PROTOCOL_VERSION)
    if not isinstance(v1_caps, Mapping):
        return TurnA2uiCapabilities(
            can_emit_a2ui=False,
            supported_catalog_ids=(),
            renderer_data_model=data_model,
            reason=(
                f"a2uiRendererCapabilities has no '{A2UI_PROTOCOL_VERSION}' entry for"
                " this turn."
            ),
        )

    catalog_list = v1_caps.get("supportedCatalogIds", [])
    if not isinstance(catalog_list, list):
        catalog_list = []
    supported = tuple(cid for cid in catalog_list if isinstance(cid, str) and cid)

    if required_catalog_id and required_catalog_id not in supported:
        return TurnA2uiCapabilities(
            can_emit_a2ui=False,
            supported_catalog_ids=supported,
            renderer_data_model=data_model,
            reason=(
                f"Required catalog '{required_catalog_id}' not advertised by renderer."
            ),
        )

    return TurnA2uiCapabilities(
        can_emit_a2ui=True,
        supported_catalog_ids=supported,
        renderer_data_model=data_model,
    )


# ---------------------------------------------------------------------------
# Strict A2UI v1.0 payload validation (official SDK + JSON Schema, fail-loud)
# ---------------------------------------------------------------------------


@functools.lru_cache(maxsize=1)
def _get_envelope_validator() -> SchemaValidator:
    """Builds a Draft 2020-12 validator with Unicode `\\p{...}` regex support."""
    envelope_schema = get_agent_to_renderer_schema_map(A2UI_PROTOCOL_VERSION)
    common_schema = get_common_types_schema_map(A2UI_PROTOCOL_VERSION)
    catalog_raw = json.loads(a2ui_macros.CATALOG_PATH.read_text(encoding="utf-8"))

    common_resource = referencing.Resource.from_contents(
        common_schema, default_specification=referencing.jsonschema.DRAFT202012
    )
    catalog_resource = referencing.Resource.from_contents(
        catalog_raw, default_specification=referencing.jsonschema.DRAFT202012
    )
    resources = [
        (
            envelope_schema.get(
                "$id", "https://a2ui.org/specification/v1_0/agent_to_renderer.json"
            ),
            referencing.Resource.from_contents(
                envelope_schema,
                default_specification=referencing.jsonschema.DRAFT202012,
            ),
        ),
        ("common_types.json", common_resource),
        (
            common_schema.get(
                "$id", "https://a2ui.org/specification/v1_0/common_types.json"
            ),
            common_resource,
        ),
        (
            "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/common_types.json",
            common_resource,
        ),
        ("catalog.json", catalog_resource),
        ("https://a2ui.org/specification/v1_0/catalog.json", catalog_resource),
        (COMPOSITE_CATALOG_ID, catalog_resource),
    ]
    registry = referencing.Registry().with_resources(resources)
    return SchemaValidator(envelope_schema, registry=registry)


@functools.lru_cache(maxsize=1)
def _get_component_validator() -> PayloadValidator:
    """Returns the official `PayloadValidator` with `STRICT_VALIDATION`."""
    return PayloadValidator(a2ui_macros.load_base_catalog(), config=STRICT_VALIDATION)


def validate_a2ui_payload(
    messages: Sequence[Mapping[str, Any]],
    *,
    active_surface_ids: Optional[set[str]] = None,
    check_topology: bool = True,
) -> list[dict[str, Any]]:
    """Strictly validates outbound A2UI v1.0 `agent_to_renderer` messages.

    Raises `A2uiValidationError` on any envelope, schema, component, duplicate-ID,
    duplicate-surface, or topology violation (no silent fallback).
    """
    if not isinstance(messages, Sequence) or isinstance(messages, (str, bytes)):
        raise A2uiValidationError("A2UI payload must be a list of message dicts.")
    if not messages:
        raise A2uiValidationError("A2UI payload must contain at least one message.")

    envelope_validator = _get_envelope_validator()
    component_validator = _get_component_validator()
    base_catalog = a2ui_macros.load_base_catalog()
    renderer_state = RendererState([base_catalog])

    known_surfaces = set(active_surface_ids or set())
    seedable_surfaces = set(known_surfaces)
    validated_messages: list[dict[str, Any]] = []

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

        schema_errors = list(envelope_validator.iter_errors(msg))
        if schema_errors:
            first = schema_errors[0]
            loc = ".".join(str(p) for p in first.absolute_path) or "<root>"
            raise A2uiValidationError(
                f"Message {idx} failed A2UI v1.0 schema at '{loc}': {first.message}"
            )

        if envelope_key == "createSurface":
            surface_id = msg["createSurface"]["surfaceId"]
            if surface_id in known_surfaces:
                raise A2uiValidationError(
                    f"Message {idx}: surfaceId '{surface_id}' is already active; "
                    "emit deleteSurface first or update in place with updateComponents."
                )
            known_surfaces.add(surface_id)
            inline_comps = msg["createSurface"].get("components")
            if isinstance(inline_comps, list):
                _validate_component_list(inline_comps, component_validator, idx)

        elif envelope_key == "deleteSurface":
            surface_id = msg["deleteSurface"]["surfaceId"]
            known_surfaces.discard(surface_id)
            seedable_surfaces.discard(surface_id)

        elif envelope_key == "updateComponents":
            comps = msg["updateComponents"]["components"]
            _validate_component_list(comps, component_validator, idx)

        if check_topology:
            _apply_to_renderer_state(renderer_state, msg, seedable_surfaces)

        validated_messages.append(msg)

    if check_topology and renderer_state.surface_ids:
        renderer_state.check_topology(renderer_state.surface_ids)

    return validated_messages


def _validate_component_list(
    components: Sequence[Mapping[str, Any]],
    validator: PayloadValidator,
    msg_index: int,
) -> None:
    seen_ids: set[str] = set()
    for comp in components:
        comp_id = comp.get("id")
        if not isinstance(comp_id, str) or not comp_id.strip():
            raise A2uiValidationError(
                f"Message {msg_index}: component is missing non-empty string 'id'."
            )
        if comp_id in seen_ids:
            raise A2uiValidationError(
                f"Message {msg_index}: duplicate component id '{comp_id}'."
            )
        seen_ids.add(comp_id)
        validator.validate_component(dict(comp))


def _apply_to_renderer_state(
    renderer_state: RendererState,
    msg: Mapping[str, Any],
    seedable_surfaces: Optional[set[str]],
) -> None:
    """Applies a message to `RendererState`, seeding pre-existing surfaces on follow-ups."""
    for key in ("updateComponents", "updateDataModel", "callRendererFunction"):
        body = msg.get(key)
        if isinstance(body, Mapping):
            sid = body.get("surfaceId")
            if (
                isinstance(sid, str)
                and seedable_surfaces
                and sid in seedable_surfaces
                and sid not in renderer_state.surface_ids
            ):
                renderer_state.apply({
                    "version": A2UI_PROTOCOL_VERSION,
                    "createSurface": {
                        "surfaceId": sid,
                        "catalogId": COMPOSITE_CATALOG_ID,
                    },
                })
                seedable_surfaces.discard(sid)
            break
    renderer_state.apply(dict(msg))


def _count_components(messages: Sequence[Any]) -> int:
    """Safely counts components across `createSurface` and `updateComponents`."""
    total = 0
    for msg in messages:
        if not isinstance(msg, Mapping):
            continue
        for key in ("createSurface", "updateComponents"):
            body = msg.get(key)
            if isinstance(body, Mapping):
                comps = body.get("components")
                if isinstance(comps, list):
                    total += len(comps)
    return total


# ---------------------------------------------------------------------------
# Registered `emit_a2ui` FunctionTool (lowers macros + validates strictly)
# ---------------------------------------------------------------------------


def emit_a2ui(
    messages_json: str,
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Expands A2UI v1.0 macro messages and strictly validates the lowered payload.

    When called inside an ADK turn (`tool_context` provided), enforces per-turn
    v1.0 capability negotiation using `tool_context.state["a2ui_turn_metadata"]`
    (failing closed when `a2uiRendererCapabilities["1.0"]` or the composite
    catalog is absent) and appends validated message lists to
    `tool_context.state["a2ui_emitted_payloads"]` for the hosting A2A adapter to
    emit as `DataPart`s (`metadata={"mimeType": "application/a2ui+json"}`).

    Args:
        messages_json: JSON array of A2UI v1.0 outbound messages containing macros
            or composite catalog primitives.
        tool_context: Optional ADK tool context for capability gating and storing
            validated payloads per invocation without polluting chat history with
            unsupported MIME blobs.

    Returns:
        Dictionary containing status, lowered `messages`, `expanded_component_count`,
        and `compression_ratio` (or structured `error` on validation failure).
    """
    active_surfaces: set[str] = set()
    if tool_context is not None:
        turn_metadata = tool_context.state.get(TURN_METADATA_STATE_KEY)
        caps = negotiate_a2ui_capabilities(turn_metadata)
        if not caps.can_emit_a2ui:
            return {
                "status": "error",
                "error": f"A2UI emission suppressed for this turn: {caps.reason}",
            }
        raw_surfaces = tool_context.state.get("a2ui_active_surfaces", [])
        if isinstance(raw_surfaces, list):
            active_surfaces = set(raw_surfaces)

    try:
        parsed = json.loads(messages_json)
    except ValueError as err:
        return {"status": "error", "error": f"Invalid JSON: {err}"}

    if isinstance(parsed, dict):
        parsed = [parsed]
    if not isinstance(parsed, list):
        return {"status": "error", "error": "Expected a JSON array of A2UI messages."}

    input_count = _count_components(parsed)

    try:
        lowered = a2ui_macros.expand_macro_messages(parsed)
        validated = validate_a2ui_payload(lowered, active_surface_ids=active_surfaces)
    except (A2uiValidationError, ValueError, TypeError) as err:
        return {"status": "error", "error": str(err)}

    expanded_count = _count_components(validated)
    for msg in validated:
        if "createSurface" in msg:
            active_surfaces.add(msg["createSurface"]["surfaceId"])
        elif "deleteSurface" in msg:
            active_surfaces.discard(msg["deleteSurface"]["surfaceId"])

    if tool_context is not None:
        tool_context.state["a2ui_active_surfaces"] = sorted(active_surfaces)
        emitted = list(tool_context.state.get("a2ui_emitted_payloads", []))
        emitted.append(validated)
        tool_context.state["a2ui_emitted_payloads"] = emitted

    ratio = round(expanded_count / max(input_count, 1), 2)
    return {
        "status": "ok",
        "mime_type": A2UI_MIME_TYPE,
        "input_component_count": input_count,
        "expanded_component_count": expanded_count,
        "compression_ratio": ratio,
        "messages": validated,
    }


# ---------------------------------------------------------------------------
# Multi-agent ADK orchestrator (uses `sub_agents` transfer, NOT `AgentTool`)
# ---------------------------------------------------------------------------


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
        "Runs 12-point brand, legal, and quality compliance audits and remixes.",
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
) -> adk_agents.LlmAgent:
    """Creates the root ADK orchestrator wired via `sub_agents` with registered `emit_a2ui`.

    Each specialist receives:
    1. A registered `FunctionTool(emit_a2ui)` (no unregistered tool names or markdown
       regex scraping).
    2. Exact synthesized JSON Schemas for its allowed macros from
       `a2ui_macros.get_inference_catalog()`.
    3. Direct ADK `sub_agents` transfer so A2UI payloads flow through session state
       without `AgentTool` stripping non-text parts.
    """
    emit_tool = FunctionTool(emit_a2ui)
    specialists: list[adk_agents.BaseAgent] = []

    for name, role_desc, macro_names in _SPECIALIST_SPECS:
        schema_snippet = a2ui_macros.format_macro_catalog_prompt_snippet(macro_names)
        instruction = (
            f"You are {name}. {role_desc}\n\nRules:\n- Only call `emit_a2ui` when the"
            " turn includes `a2uiRendererCapabilities`.\n- Pass a JSON array of A2UI"
            ' v1.0 messages (`version: "1.0"`).\n- Never reuse an active `surfaceId`'
            " with `createSurface`; use `updateComponents` to edit an existing"
            " surface, or call `deleteSurface` first.\n- Include a brief plain-text"
            f" summary after `emit_a2ui` returns `status: ok`.\n\n{schema_snippet}"
        )
        specialists.append(
            adk_agents.LlmAgent(
                name=name,
                model=model,
                description=role_desc,
                instruction=instruction,
                tools=[emit_tool],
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
            " to the most appropriate specialist sub-agent. If"
            " `a2uiRendererCapabilities` is absent for the turn, respond in concise"
            " plain text without emitting A2UI."
        ),
        sub_agents=specialists,
    )


# ---------------------------------------------------------------------------
# Bounded, cost-safe live model helpers (max 1 fallback on 404 only; no Veo retry)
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
    model: str = DEFAULT_GEMINI_MODEL,
    fallback_model: Optional[str] = FALLBACK_GEMINI_MODEL,
    timeout_sec: float = 25.0,
    client_factory: Optional[Callable[[], Any]] = None,
) -> tuple[dict[str, Any], str]:
    """Generates one A2UI v1.0 macro component JSON via `google.genai`.

    Caps fallback to at most 1 secondary model and ONLY on `404` / model-unavailable
    errors so timeouts or quota exhaustion never trigger cascading paid retries.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if client_factory is None and not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set.")

    client = client_factory() if client_factory else genai.Client(api_key=api_key)
    schema_snippet = a2ui_macros.format_macro_catalog_prompt_snippet([target_macro])
    system_instruction = (
        "Output ONLY a strict JSON object with keys `reply` (1-2 sentence summary) "
        f"and `component` (one valid `{target_macro}` macro object with `id:"
        ' "root"`).\n\n'
        f"{schema_snippet}"
    )

    candidates = [model]
    if fallback_model and fallback_model != model:
        candidates.append(fallback_model)

    last_error: Optional[Exception] = None
    for idx, candidate in enumerate(candidates):
        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=candidate,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0.4,
                        response_mime_type="application/json",
                    ),
                ),
                timeout=timeout_sec,
            )
            parsed = json.loads(getattr(response, "text", "") or "{}")
            if not isinstance(parsed, dict) or not isinstance(
                parsed.get("component"), dict
            ):
                raise ValueError(
                    "Model response missing JSON object field 'component'."
                )
            return parsed, candidate
        except Exception as err:
            last_error = err
            if idx == 0 and len(candidates) > 1 and _is_model_unavailable_error(err):
                continue
            raise

    assert last_error is not None
    raise last_error


async def generate_video_with_veo(
    prompt: str,
    *,
    model: str = DEFAULT_VEO_MODEL,
    timeout_sec: float = 90.0,
    poll_interval_sec: float = 5.0,
    client_factory: Optional[Callable[[], Any]] = None,
) -> Any:
    """Submits a single Veo job and NEVER starts a second job on timeout."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if client_factory is None and not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set.")

    client = client_factory() if client_factory else genai.Client(api_key=api_key)
    operation = await asyncio.to_thread(
        client.models.generate_videos,
        model=model,
        prompt=prompt,
    )
    deadline = time.monotonic() + timeout_sec
    while not getattr(operation, "done", False):
        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"Veo job on '{model}' timed out after {timeout_sec:.0f}s; "
                "not retrying to avoid spawning duplicate billable video jobs."
            )
        await asyncio.sleep(poll_interval_sec)
        operation = await asyncio.to_thread(client.operations.get, operation)
    return operation


# ---------------------------------------------------------------------------
# Agent card & Vertex AI Agent Engine deployment spec (`supportedCatalogIds`)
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
    """Builds the A2A AgentCard dictionary advertising A2UI v1.0 `supportedCatalogIds`.

    Returns a spec-compliant dictionary directly without importing optional
    Vertex AI / `a2a-sdk` template classes so `--dry_run` works offline.
    """
    cfg = load_agent_card_config()
    extensions = cfg.get("capabilities", {}).get("extensions", [])
    card_dict: dict[str, Any] = {
        "name": name or cfg["name"],
        "description": description or cfg["description"],
        "version": cfg.get("version", "1.0.0"),
        "url": url,
        "capabilities": {
            "streaming": True,
            "extensions": (
                extensions
                or [{
                    "uri": A2UI_V1_EXTENSION_URI,
                    "description": "A2UI v1.0 declarative UI wire protocol",
                    "params": {
                        "supportedCatalogIds": [COMPOSITE_CATALOG_ID],
                        "acceptsInlineCatalogs": False,
                    },
                }]
            ),
        },
        "defaultInputModes": cfg.get("default_input_modes", ["text/plain"]),
        "defaultOutputModes": cfg.get(
            "default_output_modes", ["text/plain", A2UI_MIME_TYPE]
        ),
        "skills": [{
            "id": "campaign-studio-a2ui",
            "name": "Campaign Studio & Asset Studio (A2UI v1.0 Macros)",
            "description": (
                "Trend discovery, personas, campaign briefs, multi-ratio ad "
                "assets with compliance review, and MMM optimization."
            ),
            "tags": ["marketing", "a2ui", "v1.0", "macros"],
        }],
    }
    return card_dict


def build_deployment_spec(
    *,
    project: str = "",
    location: str = "us-central1",
    model: str = DEFAULT_GEMINI_MODEL,
) -> dict[str, Any]:
    """Builds a dry-run deployment spec without requiring optional Vertex packages."""
    orchestrator = create_marketing_orchestrator(model=model)
    vertex_available = False
    vertex_note = "Install optional extra `uv sync --extra deploy` for Vertex deploy."
    try:
        from vertexai.preview.reasoning_engines.templates import a2a as _  # noqa: F401

        vertex_available = True
        vertex_note = "Vertex AI A2A template ready."
    except ImportError as err:
        vertex_note = f"Optional Vertex AI A2A template unavailable ({err})."

    return {
        "agent_name": orchestrator.name,
        "sub_agents": [sub.name for sub in orchestrator.sub_agents],
        "model": model,
        "protocol_version": A2UI_PROTOCOL_VERSION,
        "catalog_id": COMPOSITE_CATALOG_ID,
        "catalog_bundled_path": str(a2ui_macros.CATALOG_PATH.name),
        "registered_macros": sorted(a2ui_macros.MACRO_NAMES),
        "project": project or os.environ.get("GOOGLE_CLOUD_PROJECT", ""),
        "location": location,
        "vertex_a2a_ready": vertex_available,
        "vertex_note": vertex_note,
        "agent_card": build_agent_card(),
    }


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        description="Inspect or dry-run the Campaign Studio A2UI v1.0 ADK agent."
    )
    parser.add_argument(
        "--dry_run",
        action="store_true",
        help="Print the validated deployment spec and exit.",
    )
    parser.add_argument("--project", default="", help="Google Cloud project ID")
    parser.add_argument("--location", default="us-central1", help="Vertex AI region")
    parser.add_argument("--model", default=DEFAULT_GEMINI_MODEL, help="Gemini model ID")
    args = parser.parse_args(argv)

    spec = build_deployment_spec(
        project=args.project, location=args.location, model=args.model
    )
    if args.dry_run:
        print(json.dumps(spec, indent=2))
        return
    print(
        "Use --dry_run to inspect the deployment spec, or deploy via the optional "
        "Vertex AI `[deploy]` extra described in README.md."
    )


if __name__ == "__main__":
    main()
