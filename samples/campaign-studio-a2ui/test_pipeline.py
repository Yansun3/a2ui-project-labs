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

"""Hermetic pytest suite for the Campaign Studio A2UI v1.0 sample.

All default tests run strictly offline (`use_live_gemini=False`) with live
credential environment variables isolated so running `pytest` never incurs
billable API calls.
"""

from __future__ import annotations

import asyncio
import http.client
import http.server
import json
from pathlib import Path
import threading
import types
import urllib.error
import urllib.request

from a2a import types as a2a_types
from a2ui.a2a import (
    A2UI_MIME_TYPE,
    create_a2ui_parts,
    get_a2ui_messages,
    is_a2ui_part,
)
from a2ui.adk import (
    A2uiInstruction,
    A2uiProcessorStore,
    SendA2uiToClientToolset,
)
from a2ui.core import A2uiValidationError, PayloadValidator, STRICT_VALIDATION
from a2ui.utils import RendererState
from google.adk.a2a.executor.a2a_agent_executor import A2aAgentExecutor
from google.adk.runners import InMemoryRunner
from google.adk.tools.agent_tool import AgentTool
from pydantic import ValidationError
import pytest

import a2ui_macros
import deploy_agent
import interactive_demo

SAMPLE_DIR = Path(__file__).resolve().parent


@pytest.fixture(autouse=True)
def _isolate_live_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevents default tests from reading ambient Gemini or GCP credentials."""
    for var in (
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "GOOGLE_CLOUD_PROJECT",
        "GOOGLE_APPLICATION_CREDENTIALS",
    ):
        monkeypatch.delenv(var, raising=False)


# ---------------------------------------------------------------------------
# Official MacroExpander, two-way `@path` bindings & Express DSL round-trip
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("macro_name", sorted(a2ui_macros.MACRO_NAMES))
def test_all_macros_validate_lower_and_decompile_to_express(
    macro_name: str,
) -> None:
    """Every macro validates in `$defs.anyComponent`, lowers strictly, and decompiles."""
    component, initial_data = interactive_demo.build_preset_macro_turn(
        macro_name, "Matcha Espresso Tonic"
    )
    inf_validator = PayloadValidator(
        a2ui_macros.get_inference_catalog(), config=STRICT_VALIDATION
    )
    inf_validator.validate_component(component)

    sid = f"test-{macro_name.lower()}"
    raw_messages: list[dict[str, object]] = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": sid,
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
                "sendDataModel": True,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": sid,
                "components": [component],
            },
        },
    ]
    for path, val in initial_data.items():
        raw_messages.append({
            "version": "1.0",
            "updateDataModel": {"surfaceId": sid, "path": path, "value": val},
        })

    # Decompile macro turn to Express DSL.
    express = deploy_agent.decompile_to_express(
        raw_messages, surface_id=sid, use_macros=True
    )
    assert macro_name in express

    validated = deploy_agent.lower_and_validate_messages(raw_messages)
    expanded_comps = validated[1]["updateComponents"]["components"]
    assert len(expanded_comps) >= 4
    assert all(c["component"] not in a2ui_macros.MACRO_NAMES for c in expanded_comps)


def test_two_way_path_bindings_and_nested_composition() -> None:
    """Interactive controls bind `@path` values shared with labels and action contexts."""
    mmm_turn = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "mmm-1",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
                "sendDataModel": True,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "mmm-1",
                "components": [{
                    "id": "root",
                    "component": "CampaignOptimizationPanel",
                    "budget_path": "/mmm/custom_budget",
                }],
            },
        },
        {
            "version": "1.0",
            "updateDataModel": {
                "surfaceId": "mmm-1",
                "path": "/mmm/custom_budget",
                "value": 650,
            },
        },
    ]
    lowered = deploy_agent.lower_and_validate_messages(mmm_turn)
    comps = lowered[1]["updateComponents"]["components"]
    slider = next(c for c in comps if c["component"] == "MaterialSlider")
    apply_btn = next(
        c
        for c in comps
        if c["component"] == "MaterialButton"
        and c["action"]["event"]["name"] == "applyMmmOptimization"
    )
    fmt_texts = [
        c
        for c in comps
        if c["component"] == "MaterialText"
        and isinstance(c.get("text"), dict)
        and c["text"].get("@call") == "formatString"
    ]
    assert slider["value"] == {"@path": "/mmm/custom_budget"}
    assert apply_btn["action"]["event"]["context"]["total_budget_k"] == {
        "@path": "/mmm/custom_budget"
    }
    assert len(fmt_texts) == 1
    assert "/mmm/custom_budget" in fmt_texts[0]["text"]["args"]["value"]

    # TrendExplanationCanvas shares `platform_path` across chips and action context.
    trend_comp, _ = interactive_demo.build_preset_macro_turn(
        "TrendExplanationCanvas", "Matcha"
    )
    trend_lowered = deploy_agent.lower_and_validate_messages([
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "tr-1",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {"surfaceId": "tr-1", "components": [trend_comp]},
        },
    ])
    t_comps = trend_lowered[1]["updateComponents"]["components"]
    chips = next(c for c in t_comps if c["component"] == "MaterialChips")
    tabs = next(c for c in t_comps if c["component"] == "MaterialTabs")
    assert chips["value"] == {"@path": "/trend/platform"}
    assert chips["action"]["event"]["context"]["platform"] == {
        "@path": "/trend/platform"
    }
    assert tabs["activeTab"] == {"@path": "/trend/active_tab"}

    # CampaignStudioShell composes CampaignOptimizationPanel + CampaignOverviewBoard.
    shell_comp, _ = interactive_demo.build_preset_macro_turn(
        "CampaignStudioShell", "Launch"
    )
    shell_lowered = deploy_agent.lower_and_validate_messages([
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "sh-1",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {"surfaceId": "sh-1", "components": [shell_comp]},
        },
    ])
    s_comps = shell_lowered[1]["updateComponents"]["components"]
    assert any(
        c["component"] == "MaterialSlider"
        and c["value"] == {"@path": "/mmm/total_budget_k"}
        for c in s_comps
    )
    assert any(
        c["component"] == "MaterialButton"
        and c.get("action", {}).get("event", {}).get("name") == "approveBrief"
        for c in s_comps
    )


def test_macros_have_no_fabricated_fixture_defaults() -> None:
    """Omitting optional rows renders clean empty states instead of fake findings."""
    lowered = deploy_agent.lower_and_validate_messages([
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "empty-asset",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "empty-asset",
                "components": [{
                    "id": "root",
                    "component": "AssetStudioCanvas",
                    "campaign_name": "Clean Launch",
                    "headline": "Hello",
                    "description": "World",
                    "version_number": 2,
                }],
            },
        },
    ])
    dumped = json.dumps(lowered)
    assert "No compliance checks run yet." in dumped
    assert "No aspect-ratio variants generated yet." in dumped
    assert "Claim Substantiation" not in dumped
    assert "Generate v3 Brand-Safe Remix" in dumped

    # VideoItem omits `Open video` button when url is None.
    video_lowered = deploy_agent.lower_and_validate_messages([
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "no-url",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "no-url",
                "components": [{
                    "id": "root",
                    "component": "TrendExplanationCanvas",
                    "trend_name": "Topic",
                    "summary": "Sum",
                    "key_identifiers": "#t",
                    "user_participation": "P",
                    "audience_profile": "A",
                    "timeline": "T",
                    "top_videos": [{"title": "Clip", "channel": "Ch", "views": "1K"}],
                }],
            },
        },
    ])
    assert "playVideo" not in json.dumps(video_lowered)

    # TrendItem requires an explicit `id`.
    with pytest.raises(ValidationError):
        a2ui_macros.TrendItem(title="Missing ID")  # type: ignore[call-arg]


def test_data_binding_preserved_and_null_data_model_deletion() -> None:
    """Preserves `@path` in action contexts and `updateDataModel` `value: null`."""
    raw_messages = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "binding-test",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "binding-test",
                "components": [{
                    "id": "root",
                    "component": "TrendExplanationCanvas",
                    "trend_name": {"@path": "/trend/name"},
                    "summary": "Summary text",
                    "key_identifiers": "#tag",
                    "user_participation": "Reviews",
                    "audience_profile": "Collectors",
                    "timeline": "Q4 2026",
                }],
            },
        },
        {
            "version": "1.0",
            "updateDataModel": {
                "surfaceId": "binding-test",
                "path": "/trend/obsolete",
                "value": None,
            },
        },
    ]
    lowered = deploy_agent.lower_and_validate_messages(raw_messages)
    buttons = [
        c
        for c in lowered[1]["updateComponents"]["components"]
        if c["component"] == "MaterialButton"
        and c.get("action", {}).get("event", {}).get("name") == "saveTrendToSources"
    ]
    assert len(buttons) == 1
    assert buttons[0]["action"]["event"]["context"]["trend_name"] == {
        "@path": "/trend/name"
    }
    # v1.0 key deletion retains `"value": None` (not stripped by exclude_none).
    delete_msg = lowered[2]["updateDataModel"]
    assert "value" in delete_msg and delete_msg["value"] is None


def test_metadata_extensions_forwarded_per_v1_spec() -> None:
    """v1.0 `@metadata` permits `extensions` and forwards cleanly onto expanded root."""
    raw_messages = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "meta-test",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "meta-test",
                "components": [{
                    "id": "root",
                    "component": "TrendInsightCard",
                    "trend_id": "t-meta",
                    "trend_name": "Matcha Tonic",
                    "@metadata": {"extensions": {"source": "macro-test"}},
                }],
            },
        },
    ]
    lowered = deploy_agent.lower_and_validate_messages(raw_messages)
    root_comp = next(
        c for c in lowered[1]["updateComponents"]["components"] if c["id"] == "root"
    )
    assert root_comp["@metadata"]["extensions"] == {"source": "macro-test"}


# ---------------------------------------------------------------------------
# Strict v1.0 negative validation & incremental follow-up updates
# ---------------------------------------------------------------------------


def test_rejects_missing_non_object_and_duplicate_ids() -> None:
    missing_id = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "s1",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "s1",
                "components": [{
                    "component": "TrendInsightCard",
                    "trend_id": "t1",
                    "trend_name": "A",
                }],
            },
        },
    ]
    with pytest.raises(A2uiValidationError, match="missing required non-empty 'id'"):
        a2ui_macros.expand_macro_messages(missing_id)

    non_object = [{
        "version": "1.0",
        "updateComponents": {"surfaceId": "s1", "components": ["not-a-dict"]},
    }]
    with pytest.raises(A2uiValidationError, match="must be a JSON object"):
        a2ui_macros.expand_macro_messages(non_object)

    duplicate_id = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "s1",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "s1",
                "components": [
                    {"id": "dup", "component": "MaterialText", "text": "One"},
                    {"id": "dup", "component": "MaterialText", "text": "Two"},
                ],
            },
        },
    ]
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(duplicate_id)


def test_rejects_v09_binding_unknown_prop_invalid_usage_hint_and_dangling_child() -> (
    None
):
    def _wrap(components: list[dict[str, object]]) -> list[dict[str, object]]:
        return [
            {
                "version": "1.0",
                "createSurface": {
                    "surfaceId": "neg-surface",
                    "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
                },
            },
            {
                "version": "1.0",
                "updateComponents": {
                    "surfaceId": "neg-surface",
                    "components": components,
                },
            },
        ]

    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(
            _wrap([{"id": "root", "component": "MaterialText", "text": {"path": "/x"}}])
        )
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(
            _wrap([{
                "id": "root",
                "component": "MaterialText",
                "text": "Hi",
                "usageHint": "giant-banner",
            }])
        )
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(
            _wrap([{
                "id": "root",
                "component": "MaterialText",
                "text": "Hi",
                "notARealProp": True,
            }])
        )
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(
            _wrap([{
                "id": "root",
                "component": "MaterialColumn",
                "children": ["missing-child"],
            }])
        )


@pytest.mark.parametrize(
    "renderer_only_key",
    ["action", "error", "callAgentFunction", "rendererFunctionResponse"],
)
def test_rejects_renderer_to_agent_envelopes(renderer_only_key: str) -> None:
    with pytest.raises(A2uiValidationError, match="disallowed or renderer-only"):
        deploy_agent.validate_a2ui_payload([{"version": "1.0", renderer_only_key: {}}])


def test_incremental_non_root_update_and_followup_data_model() -> None:
    """`validate_payload` accepts incremental non-root updates & data-model patches."""
    # Incremental non-root component patch on an already-active surface.
    patch_comp = [{
        "version": "1.0",
        "updateComponents": {
            "surfaceId": "already-open",
            "components": [
                {"id": "child_banner", "component": "MaterialText", "text": "Updated"}
            ],
        },
    }]
    assert (
        len(
            deploy_agent.validate_a2ui_payload(
                patch_comp, active_surface_ids={"already-open"}
            )
        )
        == 1
    )

    # Standalone follow-up updateDataModel on an active surface.
    followup_dm = [{
        "version": "1.0",
        "updateDataModel": {
            "surfaceId": "already-open",
            "path": "/studio/active_tab",
            "value": 2,
        },
    }]
    assert (
        len(
            deploy_agent.validate_a2ui_payload(
                followup_dm, active_surface_ids={"already-open"}
            )
        )
        == 1
    )

    # Rejects duplicate createSurface without deleteSurface.
    dup_create = [{
        "version": "1.0",
        "createSurface": {
            "surfaceId": "already-open",
            "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
        },
    }]
    with pytest.raises(A2uiValidationError, match="already active"):
        deploy_agent.validate_a2ui_payload(
            dup_create, active_surface_ids={"already-open"}
        )

    # Rejects updateDataModel after deleteSurface in a stateful RendererState.
    state = RendererState([a2ui_macros.load_base_catalog()])
    deploy_agent.validate_a2ui_payload(
        [{
            "version": "1.0",
            "createSurface": {
                "surfaceId": "s-del",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        }],
        state=state,
    )
    after_delete = [
        {"version": "1.0", "deleteSurface": {"surfaceId": "s-del"}},
        {
            "version": "1.0",
            "updateDataModel": {"surfaceId": "s-del", "path": "/x", "value": 1},
        },
    ]
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(after_delete, state=state)


# ---------------------------------------------------------------------------
# Official `a2ui-adk` & `a2ui-a2a` integration tests
# ---------------------------------------------------------------------------


def test_negotiate_capabilities_with_metadata_and_a2a_message() -> None:
    assert not deploy_agent.negotiate_a2ui_capabilities({}).can_emit_a2ui
    assert not deploy_agent.negotiate_a2ui_capabilities({
        "a2uiRendererCapabilities": {
            "supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]
        }
    }).can_emit_a2ui
    assert not deploy_agent.negotiate_a2ui_capabilities({
        "a2uiRendererCapabilities": {
            "0.9": {"supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]}
        }
    }).can_emit_a2ui
    assert not deploy_agent.negotiate_a2ui_capabilities({
        "a2uiRendererCapabilities": {
            "1.0": {"supportedCatalogIds": ["https://example.com/other.json"]}
        }
    }).can_emit_a2ui

    msg = a2a_types.Message(
        role=a2a_types.Role.user,
        messageId="m-1",
        parts=[a2a_types.Part(root=a2a_types.TextPart(text="Show trends"))],
        metadata={
            "a2uiRendererCapabilities": {
                "1.0": {"supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]}
            },
            "a2uiRendererDataModel": {"surfaces": {"s1": {"tab": 1}}},
        },
    )
    caps = deploy_agent.negotiate_a2ui_capabilities(msg)
    assert caps.can_emit_a2ui
    assert caps.renderer_data_model["surfaces"]["s1"]["tab"] == 1


def test_adk_orchestrator_toolset_processor_store_and_a2a_lowering() -> None:
    store = A2uiProcessorStore()
    root = deploy_agent.create_marketing_orchestrator(processor_store=store)
    assert len(root.sub_agents) == 6
    assert not any(isinstance(t, AgentTool) for t in root.tools or [])

    for sub in root.sub_agents:
        assert isinstance(sub.instruction, A2uiInstruction)
        assert any(isinstance(t, SendA2uiToClientToolset) for t in sub.tools or [])

    # Build a real A2aAgentExecutor with MacroLoweringEventConverter.
    runner = InMemoryRunner(agent=root, app_name="campaign_studio_test")
    executor = deploy_agent.build_a2a_executor(runner, store)
    assert isinstance(executor, A2aAgentExecutor)

    toolset = next(
        t for t in root.sub_agents[0].tools if isinstance(t, SendA2uiToClientToolset)
    )
    fake_ctx = types.SimpleNamespace(
        session=types.SimpleNamespace(id="sess-1"),
        actions=types.SimpleNamespace(skip_summarization=False),
    )

    # Disabled when turn metadata has no v1.0 capabilities.
    deploy_agent.configure_session_a2ui_processor(store, "sess-1", {})
    assert asyncio.run(toolset.get_tools(fake_ctx)) == []

    # Enabled when turn metadata advertises v1.0 composite catalog.
    caps = deploy_agent.configure_session_a2ui_processor(
        store,
        "sess-1",
        {
            "a2uiRendererCapabilities": {
                "1.0": {"supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]}
            }
        },
        surface_id="adk-s1",
    )
    assert caps.can_emit_a2ui
    tools = asyncio.run(toolset.get_tools(fake_ctx))
    assert len(tools) == 1

    # Invoke the official tool with Express DSL macro syntax & lower A2A part.
    macro_turn = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "adk-s1",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "adk-s1",
                "components": [{
                    "id": "root",
                    "component": "TrendInsightCard",
                    "trend_id": "t-1",
                    "trend_name": "Matcha Tonic",
                }],
            },
        },
    ]
    express_block = deploy_agent.decompile_to_express(
        macro_turn, surface_id="adk-s1", use_macros=True
    )
    tool_result = asyncio.run(
        tools[0].run_async(
            args={tools[0].A2UI_PAYLOAD_ARG_NAME: express_block}, tool_context=fake_ctx
        )
    )
    assert fake_ctx.actions.skip_summarization is True
    validated_macro_msgs = tool_result["validated_a2ui_json"]

    raw_parts = create_a2ui_parts(validated_macro_msgs, version="1.0")
    lowered_parts = deploy_agent.lower_a2ui_parts(raw_parts)
    assert lowered_parts and all(is_a2ui_part(p) for p in lowered_parts)
    assert all(p.root.metadata["mimeType"] == A2UI_MIME_TYPE for p in lowered_parts)
    transport_msgs = get_a2ui_messages(lowered_parts)
    transport_comps = [
        comp
        for msg in transport_msgs
        for key in ("createSurface", "updateComponents")
        if isinstance(msg.get(key), dict)
        and isinstance(msg[key].get("components"), list)
        for comp in msg[key]["components"]
    ]
    assert len(transport_comps) >= 6
    assert all(c["component"] not in a2ui_macros.MACRO_NAMES for c in transport_comps)

    # Cleared on a subsequent plain-text turn.
    deploy_agent.configure_session_a2ui_processor(store, "sess-1", {})
    assert asyncio.run(toolset.get_tools(fake_ctx)) == []


def test_deployment_spec_and_agent_card_use_official_extension() -> None:
    spec = deploy_agent.build_deployment_spec()
    assert spec["protocol_version"] == "1.0"
    assert spec["inference_format"] == "express"
    extensions = spec["agent_card"]["capabilities"]["extensions"]
    assert len(extensions) == 1
    params = extensions[0]["params"]
    assert "catalog_url" not in params
    assert a2ui_macros.COMPOSITE_CATALOG_ID in params["supportedCatalogIds"]


# ---------------------------------------------------------------------------
# Async Express DSL live Gemini helper (fallback ONLY on HTTP 404)
# ---------------------------------------------------------------------------


def test_gemini_express_dsl_fallback_only_on_404() -> None:
    sample_turn = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "live-1",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "live-1",
                "components": [{
                    "id": "root",
                    "component": "TrendInsightCard",
                    "trend_id": "t-live",
                    "trend_name": "Fallback OK",
                }],
            },
        },
    ]
    express_body = deploy_agent.decompile_to_express(
        sample_turn, surface_id="live-1", use_macros=True
    )
    express_text = f"Here is the spotlight card.\n\n<a2ui>\n{express_body}\n</a2ui>"
    seen: list[str] = []

    class _ErrorWithCode(RuntimeError):

        def __init__(self, msg: str, code: int) -> None:
            super().__init__(msg)
            self.code = code

    class _AsyncModels404:

        async def generate_content(self, *, model: str, **kwargs: object) -> object:
            del kwargs
            seen.append(model)
            if len(seen) == 1:
                raise _ErrorWithCode("404 model not found", 404)
            return types.SimpleNamespace(text=express_text)

    fake_404 = types.SimpleNamespace(
        aio=types.SimpleNamespace(models=_AsyncModels404())
    )
    out, used = asyncio.run(
        deploy_agent.generate_macro_with_gemini(
            "test",
            "TrendInsightCard",
            surface_id="live-1",
            model="model-a",
            fallback_model="model-b",
            client_factory=lambda: fake_404,
        )
    )
    assert used == "model-b"
    assert seen == ["model-a", "model-b"]
    assert "spotlight card" in out["reply"]
    lowered = deploy_agent.lower_and_validate_messages(out["macro_messages"])
    lowered_comps = [
        comp
        for msg in lowered
        for key in ("createSurface", "updateComponents")
        if isinstance(msg.get(key), dict)
        and isinstance(msg[key].get("components"), list)
        for comp in msg[key]["components"]
    ]
    assert any(c.get("text") == "Fallback OK" for c in lowered_comps)

    seen_quota: list[str] = []

    class _AsyncModels429:

        async def generate_content(self, *, model: str, **kwargs: object) -> object:
            del kwargs
            seen_quota.append(model)
            raise _ErrorWithCode("429 quota exceeded", 429)

    fake_429 = types.SimpleNamespace(
        aio=types.SimpleNamespace(models=_AsyncModels429())
    )
    with pytest.raises(_ErrorWithCode):
        asyncio.run(
            deploy_agent.generate_macro_with_gemini(
                "test",
                "TrendInsightCard",
                surface_id="live-1",
                model="model-a",
                fallback_model="model-b",
                client_factory=lambda: fake_429,
            )
        )
    assert seen_quota == ["model-a"]


# ---------------------------------------------------------------------------
# Hermetic loopback HTTP integration tests (strictly offline, flake-free 413)
# ---------------------------------------------------------------------------


def test_inspector_http_endpoints_and_security_controls() -> None:
    handler_cls = interactive_demo.create_handler_class()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    try:
        with opener.open(f"http://127.0.0.1:{port}/", timeout=10) as resp:
            assert resp.status == 200
            assert resp.headers.get("Access-Control-Allow-Origin") is None
            html = resp.read().decode("utf-8")
            assert "innerHTML" not in html
            assert "Visual Preview" in html
            assert "Express DSL" in html

        def _post(
            path: str, payload: dict[str, object]
        ) -> tuple[int, dict[str, object]]:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with opener.open(req, timeout=10) as resp:
                    assert resp.headers.get("Access-Control-Allow-Origin") is None
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                return err.code, json.loads(err.read().decode("utf-8"))

        # Turn 1: createSurface (sendDataModel=True) + updateComponents + updateDataModel.
        st1, body1 = _post(
            "/api/chat",
            {
                "session_id": "s-test",
                "prompt": "Analyze the Matcha Espresso Tonic trend",
                "use_live_gemini": False,
            },
        )
        assert st1 == 200
        assert body1["backend_mode"] == "deterministic_local"
        assert body1["expanded_messages"][0]["createSurface"]["sendDataModel"] is True
        assert any("updateDataModel" in m for m in body1["expanded_messages"])
        assert "TrendExplanationCanvas" in body1["express_dsl"]
        surface_id = body1["surface_id"]

        # Turn 2 on same surfaceId: updates in place WITHOUT repeating createSurface.
        st2, body2 = _post(
            "/api/chat",
            {
                "session_id": "s-test",
                "surface_id": surface_id,
                "prompt": "Refine Matcha Espresso Tonic summary",
                "use_live_gemini": False,
            },
        )
        assert st2 == 200
        assert all("createSurface" not in m for m in body2["expanded_messages"])
        assert body2["surface_id"] == surface_id

        # Turn 2b with replace_surface=True emits deleteSurface + new unique surfaceId.
        st2b, body2b = _post(
            "/api/chat",
            {
                "session_id": "s-test",
                "surface_id": surface_id,
                "replace_surface": True,
                "prompt": "Replace with fresh Matcha Espresso Tonic surface",
                "use_live_gemini": False,
            },
        )
        assert st2b == 200
        assert body2b["expanded_messages"][0]["deleteSurface"]["surfaceId"] == (
            surface_id
        )
        assert "createSurface" in body2b["expanded_messages"][1]
        assert body2b["surface_id"] != surface_id

        # Asset studio route offline.
        st3, body3 = _post(
            "/api/asset_studio",
            {
                "session_id": "s-test",
                "prompt": "Smart electric commuter bike launch",
                "use_live_gemini": False,
            },
        )
        assert st3 == 200
        assert body3["macro_name"] == "AssetStudioCanvas"

        # Remote streamAssist calls are unconditionally rejected.
        st4, _ = _post(
            "/api/chat",
            {
                "prompt": "test",
                "use_live_gemini": False,
                "use_remote_stream_assist": True,
            },
        )
        assert st4 == 403

        # Oversized Content-Length rejected with 413 (header-only avoids EPIPE race).
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.putrequest("POST", "/api/chat")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(interactive_demo.MAX_BODY_BYTES + 16))
            conn.endheaders()
            resp = conn.getresponse()
            resp.read()
            assert resp.status == 413
        finally:
            conn.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_no_internal_marketing_labels_or_placeholder_urls_in_source() -> None:
    forbidden = (
        "Google Grade Guidance",
        "Brand Studio+",
        "PA Brand Guidelines",
        "a2ui_metadata.json",
        "dQw4w9WgXcQ",
    )
    for path in SAMPLE_DIR.glob("*.py"):
        if path.name == "test_pipeline.py":
            continue
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"Found forbidden token {token!r} in {path.name}"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
