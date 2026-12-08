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
import http.server
import json
from pathlib import Path
import threading
import types
import urllib.error
import urllib.parse
import urllib.request

from a2ui.core import A2uiValidationError, PayloadValidator, STRICT_VALIDATION
from google.adk.tools.agent_tool import AgentTool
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
# Official MacroExpander & strict inference/transport catalog validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("macro_name", sorted(a2ui_macros.MACRO_NAMES))
def test_all_macros_validate_in_inference_and_transport_catalogs(
    macro_name: str,
) -> None:
    """Every macro validates in `$defs.anyComponent` and lowers to strict v1.0 primitives."""
    component = interactive_demo.build_preset_macro_component(
        macro_name, "Matcha Espresso Tonic"
    )
    inf_validator = PayloadValidator(
        a2ui_macros.get_inference_catalog(), config=STRICT_VALIDATION
    )
    inf_validator.validate_component(component)

    raw_messages = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": f"test-{macro_name.lower()}",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": f"test-{macro_name.lower()}",
                "components": [component],
            },
        },
    ]
    lowered = a2ui_macros.expand_macro_messages(raw_messages)
    validated = deploy_agent.validate_a2ui_payload(lowered)
    expanded_comps = validated[1]["updateComponents"]["components"]
    assert len(expanded_comps) >= 4
    assert all(c["component"] not in a2ui_macros.MACRO_NAMES for c in expanded_comps)


def test_data_binding_preserved_in_action_context() -> None:
    """Regression test: `DynamicString` bindings are not stringified via `str(...)`."""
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
    ]
    lowered = a2ui_macros.expand_macro_messages(raw_messages)
    deploy_agent.validate_a2ui_payload(lowered)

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
                    "trend_name": "Matcha Tonic",
                    "@metadata": {"extensions": {"source": "macro-test"}},
                }],
            },
        },
    ]
    lowered = a2ui_macros.expand_macro_messages(raw_messages)
    deploy_agent.validate_a2ui_payload(lowered)
    root_comp = next(
        c for c in lowered[1]["updateComponents"]["components"] if c["id"] == "root"
    )
    assert root_comp["@metadata"]["extensions"] == {"source": "macro-test"}


# ---------------------------------------------------------------------------
# Negative validation tests (catches bugs the old shallow validator missed)
# ---------------------------------------------------------------------------


def test_rejects_missing_id_and_duplicate_ids() -> None:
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
                "components": [{"component": "TrendInsightCard", "trend_name": "A"}],
            },
        },
    ]
    with pytest.raises(A2uiValidationError, match="missing required non-empty 'id'"):
        a2ui_macros.expand_macro_messages(missing_id)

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
    with pytest.raises(A2uiValidationError, match="duplicate component id"):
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

    # Legacy v0.9 `{"path": ...}` binding instead of `{"@path": ...}`.
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(
            _wrap([{"id": "root", "component": "MaterialText", "text": {"path": "/x"}}])
        )

    # Invalid usageHint enum value.
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(
            _wrap([{
                "id": "root",
                "component": "MaterialText",
                "text": "Hi",
                "usageHint": "giant-banner",
            }])
        )

    # Unknown component property.
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(
            _wrap([{
                "id": "root",
                "component": "MaterialText",
                "text": "Hi",
                "notARealProp": True,
            }])
        )

    # Dangling child ID reference.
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


def test_rejects_duplicate_create_surface_without_delete() -> None:
    msg = [{
        "version": "1.0",
        "createSurface": {
            "surfaceId": "already-open",
            "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
        },
    }]
    with pytest.raises(A2uiValidationError, match="already active"):
        deploy_agent.validate_a2ui_payload(msg, active_surface_ids={"already-open"})


def test_followup_update_data_model_seeds_active_surface_and_rejects_after_delete() -> (
    None
):
    followup = [{
        "version": "1.0",
        "updateDataModel": {
            "surfaceId": "already-open",
            "path": "/activeTab",
            "value": 1,
        },
    }]
    validated = deploy_agent.validate_a2ui_payload(
        followup, active_surface_ids={"already-open"}
    )
    assert len(validated) == 1

    # Updating a surface deleted earlier in the same payload must be rejected.
    after_delete = [
        {"version": "1.0", "deleteSurface": {"surfaceId": "already-open"}},
        {
            "version": "1.0",
            "updateDataModel": {
                "surfaceId": "already-open",
                "path": "/activeTab",
                "value": 2,
            },
        },
    ]
    with pytest.raises(A2uiValidationError):
        deploy_agent.validate_a2ui_payload(
            after_delete, active_surface_ids={"already-open"}
        )


def test_emit_a2ui_tool_returns_structured_error_on_malformed_macro() -> None:
    result = deploy_agent.emit_a2ui(
        json.dumps([
            {
                "version": "1.0",
                "createSurface": {
                    "surfaceId": "bad-1",
                    "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
                },
            },
            {
                "version": "1.0",
                "updateComponents": {
                    "surfaceId": "bad-1",
                    "components": [{
                        "id": "root",
                        "component": "TrendExplanationCanvas",
                        # Missing required summary / pillars.
                        "trend_name": "Incomplete",
                    }],
                },
            },
        ])
    )
    assert result["status"] == "error"
    assert "error" in result


@pytest.mark.parametrize(
    "bad_payload",
    [
        [123],
        [{"version": "1.0", "updateComponents": None}],
        [{
            "version": "1.0",
            "updateComponents": {"surfaceId": "s1", "components": None},
        }],
        [{
            "version": "1.0",
            "updateComponents": {"surfaceId": "s1", "components": ["not-a-dict"]},
        }],
    ],
)
def test_emit_a2ui_handles_malformed_shapes_without_crashing(
    bad_payload: list[object],
) -> None:
    result = deploy_agent.emit_a2ui(json.dumps(bad_payload))
    assert result["status"] == "error"
    assert "error" in result


# ---------------------------------------------------------------------------
# Per-turn capability negotiation, ADK orchestrator, URLs & cost safeguards
# ---------------------------------------------------------------------------


def test_negotiate_a2ui_capabilities_per_turn() -> None:
    absent = deploy_agent.negotiate_a2ui_capabilities({})
    assert not absent.can_emit_a2ui

    # Flat/unversioned and other-version entries must be rejected per v1.0 spec.
    unversioned = deploy_agent.negotiate_a2ui_capabilities({
        "a2uiRendererCapabilities": {
            "supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]
        }
    })
    assert not unversioned.can_emit_a2ui

    other_version = deploy_agent.negotiate_a2ui_capabilities({
        "a2uiRendererCapabilities": {
            "0.9": {"supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]}
        }
    })
    assert not other_version.can_emit_a2ui

    wrong_catalog = deploy_agent.negotiate_a2ui_capabilities({
        "a2uiRendererCapabilities": {
            "1.0": {"supportedCatalogIds": ["https://example.com/other.json"]}
        }
    })
    assert not wrong_catalog.can_emit_a2ui

    valid = deploy_agent.negotiate_a2ui_capabilities({
        "a2uiRendererCapabilities": {
            "1.0": {"supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]}
        },
        "a2uiRendererDataModel": {"surfaces": {"s1": {"tab": 0}}},
    })
    assert valid.can_emit_a2ui
    assert valid.renderer_data_model["surfaces"]["s1"]["tab"] == 0


def test_emit_a2ui_enforces_per_turn_capabilities_with_tool_context() -> None:
    valid_payload = json.dumps([
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "cap-s1",
                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "cap-s1",
                "components": [{
                    "id": "root",
                    "component": "TrendInsightCard",
                    "trend_name": "Matcha Tonic",
                }],
            },
        },
    ])

    # Missing or unversioned turn metadata fails closed.
    empty_ctx = types.SimpleNamespace(state={})
    denied_missing = deploy_agent.emit_a2ui(valid_payload, tool_context=empty_ctx)
    assert denied_missing["status"] == "error"
    assert "suppressed" in denied_missing["error"]
    assert "a2ui_emitted_payloads" not in empty_ctx.state

    unversioned_ctx = types.SimpleNamespace(
        state={
            deploy_agent.TURN_METADATA_STATE_KEY: {
                "a2uiRendererCapabilities": {
                    "supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]
                }
            }
        }
    )
    denied_unversioned = deploy_agent.emit_a2ui(
        valid_payload, tool_context=unversioned_ctx
    )
    assert denied_unversioned["status"] == "error"

    # Valid v1.0 turn metadata emits and records state.
    valid_ctx = types.SimpleNamespace(
        state={
            deploy_agent.TURN_METADATA_STATE_KEY: {
                "a2uiRendererCapabilities": {
                    "1.0": {"supportedCatalogIds": [a2ui_macros.COMPOSITE_CATALOG_ID]}
                }
            }
        }
    )
    allowed = deploy_agent.emit_a2ui(valid_payload, tool_context=valid_ctx)
    assert allowed["status"] == "ok"
    assert valid_ctx.state["a2ui_active_surfaces"] == ["cap-s1"]
    assert len(valid_ctx.state["a2ui_emitted_payloads"]) == 1


def test_orchestrator_uses_sub_agents_with_registered_emit_a2ui_and_schemas() -> None:
    root = deploy_agent.create_marketing_orchestrator()
    assert len(root.sub_agents) == 6
    assert not any(isinstance(t, AgentTool) for t in root.tools or [])

    for sub in root.sub_agents:
        tool_names = [getattr(t, "name", "") for t in sub.tools or []]
        assert "emit_a2ui" in tool_names
        assert "Allowed A2UI v1.0 macro schemas" in str(sub.instruction)


def test_deployment_spec_and_agent_card_use_supported_catalog_ids() -> None:
    spec = deploy_agent.build_deployment_spec()
    assert spec["protocol_version"] == "1.0"
    extensions = spec["agent_card"]["capabilities"]["extensions"]
    assert len(extensions) == 1
    params = extensions[0]["params"]
    assert "catalog_url" not in params
    assert a2ui_macros.COMPOSITE_CATALOG_ID in params["supportedCatalogIds"]


def test_strict_url_and_host_validation() -> None:
    assert deploy_agent.is_exact_video_url("https://www.youtube.com/watch?v=abc123")
    assert deploy_agent.is_exact_video_url("https://youtu.be/abc123")
    assert not deploy_agent.is_exact_video_url("https://evil-youtube.com/watch?v=abc")
    assert not deploy_agent.is_exact_video_url("javascript:alert(1)")
    assert deploy_agent.is_grounded_deep_url("https://example.com/articles/trend")
    assert not deploy_agent.is_grounded_deep_url("https://www.google.com/search?q=x")
    assert not deploy_agent.is_grounded_deep_url("https://evil-google.com")


def test_veo_does_not_retry_after_timeout() -> None:
    calls: list[str] = []

    class _FakeModels:

        def generate_videos(self, *, model: str, prompt: str) -> object:
            del prompt
            calls.append(model)
            return types.SimpleNamespace(done=False)

    class _FakeOps:

        def get(self, op: object) -> object:
            return op

    fake_client = types.SimpleNamespace(models=_FakeModels(), operations=_FakeOps())
    with pytest.raises(TimeoutError, match="not retrying"):
        asyncio.run(
            deploy_agent.generate_video_with_veo(
                "product shot",
                timeout_sec=0.0,
                poll_interval_sec=0.0,
                client_factory=lambda: fake_client,
            )
        )
    assert len(calls) == 1


def test_gemini_fallback_only_on_404() -> None:
    seen: list[str] = []

    class _ErrorWithCode(RuntimeError):

        def __init__(self, msg: str, code: int) -> None:
            super().__init__(msg)
            self.code = code

    class _Models404:

        def generate_content(self, *, model: str, **kwargs: object) -> object:
            del kwargs
            seen.append(model)
            if len(seen) == 1:
                raise _ErrorWithCode("404 model not found", 404)
            return types.SimpleNamespace(
                text=json.dumps({
                    "reply": "ok",
                    "component": {
                        "id": "root",
                        "component": "TrendInsightCard",
                        "trend_name": "Fallback OK",
                    },
                })
            )

    out, used = asyncio.run(
        deploy_agent.generate_macro_with_gemini(
            "test",
            "TrendInsightCard",
            model="model-a",
            fallback_model="model-b",
            client_factory=lambda: types.SimpleNamespace(models=_Models404()),
        )
    )
    assert used == "model-b"
    assert seen == ["model-a", "model-b"]
    assert out["component"]["trend_name"] == "Fallback OK"

    seen_quota: list[str] = []

    class _Models429:

        def generate_content(self, *, model: str, **kwargs: object) -> object:
            del kwargs
            seen_quota.append(model)
            raise _ErrorWithCode("429 quota exceeded", 429)

    with pytest.raises(_ErrorWithCode):
        asyncio.run(
            deploy_agent.generate_macro_with_gemini(
                "test",
                "TrendInsightCard",
                model="model-a",
                fallback_model="model-b",
                client_factory=lambda: types.SimpleNamespace(models=_Models429()),
            )
        )
    assert seen_quota == ["model-a"]


# ---------------------------------------------------------------------------
# Hermetic loopback HTTP integration tests (strictly offline)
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
            assert "not a native A2UI renderer" in html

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

        # Turn 1: emits createSurface + updateComponents (`use_live_gemini=False`).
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
        assert "createSurface" in body1["expanded_messages"][0]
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

        # Turn 2b with replace_surface=True emits deleteSurface + new surfaceId.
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
        assert "deleteSurface" in body2b["expanded_messages"][0]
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

        # Oversized body rejected with 413.
        oversized_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/chat",
            data=b"x" * (interactive_demo.MAX_BODY_BYTES + 16),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            opener.open(oversized_req, timeout=10)
        assert exc_info.value.code == 413
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_setup_script_oauth_uri_is_url_encoded_and_uses_supported_catalog_ids() -> None:
    import setup_discovery_engine

    uri = setup_discovery_engine.build_oauth_authorization_uri("id with space&x=1")
    parsed = urllib.parse.urlparse(uri)
    params = urllib.parse.parse_qs(parsed.query)
    assert params["client_id"] == ["id with space&x=1"]

    patch = setup_discovery_engine.build_agent_patch_body(
        project="p",
        project_number="123",
        app_id="app",
        agent_id="agent",
        auth_id="auth",
        location="us-central1",
        reasoning_engine_id="re",
    )
    ext_params = patch["a2aAgent"]["capabilities"]["extensions"][0]["params"]
    assert "catalog_url" not in ext_params
    assert ext_params["supportedCatalogIds"] == [a2ui_macros.COMPOSITE_CATALOG_ID]


def test_no_internal_marketing_labels_or_tmp_metadata_in_source() -> None:
    forbidden = (
        "Google Grade Guidance",
        "Brand Studio+",
        "PA Brand Guidelines",
        "a2ui_metadata.json",
    )
    for path in SAMPLE_DIR.glob("*.py"):
        if path.name == "test_pipeline.py":
            continue
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"Found forbidden token {token!r} in {path.name}"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
