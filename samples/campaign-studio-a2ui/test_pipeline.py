"""Unit tests for A2UI v1.0 Macros, ADK Streaming, and Demo Scenarios 1 & 2."""

from __future__ import annotations

import asyncio
import http.server
import json
import os
import sys
import tempfile
import threading
import urllib.request

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
if _PACKAGE_DIR not in sys.path:
  sys.path.insert(0, _PACKAGE_DIR)

import a2ui_macros  # pylint: disable=g-import-not-at-top,wrong-import-position
import deploy_agent  # pylint: disable=g-import-not-at-top,wrong-import-position
from google.adk.models import llm_response as adk_llm_response  # pylint: disable=g-import-not-at-top,wrong-import-position
from google.genai import types  # pylint: disable=g-import-not-at-top,wrong-import-position
import interactive_demo  # pylint: disable=g-import-not-at-top,wrong-import-position

try:
  from google.adk.a2a._compat import is_data_part  # pylint: disable=g-import-not-at-top
  from google.adk.a2a._compat import is_text_part  # pylint: disable=g-import-not-at-top
  from google.adk.a2a.converters.part_converter import convert_genai_part_to_a2a_part  # pylint: disable=g-import-not-at-top

  HAVE_ADK_A2A_CONVERTER = True
except ImportError:
  is_data_part = None
  is_text_part = None
  convert_genai_part_to_a2a_part = None
  HAVE_ADK_A2A_CONVERTER = False

AccessibilityAttributes = a2ui_macros.AccessibilityAttributes
Action = a2ui_macros.Action
ActionEvent = a2ui_macros.ActionEvent
Button = a2ui_macros.Button
CAMPAIGN_STUDIO_MACROS = a2ui_macros.CAMPAIGN_STUDIO_MACROS
COMPOSITE_CATALOG_URL = a2ui_macros.COMPOSITE_CATALOG_URL
Card = a2ui_macros.Card
Child = a2ui_macros.Child
Column = a2ui_macros.Column
DynamicString = a2ui_macros.DynamicString
FunctionCall = a2ui_macros.FunctionCall
MacroExpander = a2ui_macros.MacroExpander
Text = a2ui_macros.Text
macro = a2ui_macros.macro

CAMPAIGN_STUDIO_MACRO_TEMPLATE_JSON = (
    deploy_agent.CAMPAIGN_STUDIO_MACRO_TEMPLATE_JSON
)
A2UI_STREAM_MIME_TYPE = deploy_agent.A2UI_STREAM_MIME_TYPE
EMIT_A2UI_SUCCESS = deploy_agent.EMIT_A2UI_SUCCESS
DEFAULT_GEMINI_FLASH_MODEL = deploy_agent.DEFAULT_GEMINI_FLASH_MODEL
INBOUND_UI_ACTION_PREFIX = deploy_agent.INBOUND_UI_ACTION_PREFIX
GEMINI_MODEL_CASCADE = deploy_agent.GEMINI_MODEL_CASCADE
REFERENCE_DEPLOYMENTS = deploy_agent.REFERENCE_DEPLOYMENTS
A2aTaskBridge = deploy_agent.A2aTaskBridge
TEMPLATE_1_JSON = deploy_agent.TEMPLATE_1_JSON
TREND_EXPLANATION_MACRO_TEMPLATE_JSON = (
    deploy_agent.TREND_EXPLANATION_MACRO_TEMPLATE_JSON
)
build_a2ui_action_step = deploy_agent.build_a2ui_action_step
convert_a2ui_document_to_text = deploy_agent.convert_a2ui_document_to_text
create_marketing_orchestrator = deploy_agent.create_marketing_orchestrator
emit_a2ui = deploy_agent.emit_a2ui
get_campaign_studio_expander = deploy_agent.get_campaign_studio_expander
get_campaign_studio_inference_catalog = (
    deploy_agent.get_campaign_studio_inference_catalog
)
is_exact_video_url = deploy_agent.is_exact_video_url
is_grounded_deep_url = deploy_agent.is_grounded_deep_url
read_a2ui_metadata_file = deploy_agent.read_a2ui_metadata_file
separate_a2ui_data_from_text = deploy_agent.separate_a2ui_data_from_text
sync_a2ui_metadata_file = deploy_agent.sync_a2ui_metadata_file
validate_a2ui_payload = deploy_agent.validate_a2ui_payload

EXPLORE_TRENDS_CATALOG = interactive_demo.EXPLORE_TRENDS_CATALOG
SCENARIO_1_SOCIAL_POSTS = interactive_demo.SCENARIO_1_SOCIAL_POSTS
SCENARIO_1_VOLUME_POINTS = interactive_demo.SCENARIO_1_VOLUME_POINTS
process_campaign_prompt = interactive_demo.process_campaign_prompt


async def test_basic_separation() -> None:
  """Verifies A2UI JSON block extraction from conversational text."""
  llm_text = (
      "Here is the trend analysis for Lego Dragon Ball Shenron"
      f" Set:\n\n{TEMPLATE_1_JSON}\n\nHope this helps!"
  )
  resp = adk_llm_response.LlmResponse(
      content=types.Content(
          parts=[types.Part.from_text(text=llm_text)],
          role="model",
      )
  )
  processed = await separate_a2ui_data_from_text(None, resp)
  assert len(processed.content.parts) == 3

  for part in processed.content.parts:
    inline = getattr(part, "inline_data", None)
    if inline:
      assert inline.mime_type == A2UI_STREAM_MIME_TYPE
      if HAVE_ADK_A2A_CONVERTER and convert_genai_part_to_a2a_part is not None:
        a2a_part = convert_genai_part_to_a2a_part(part)
        if a2a_part:
          assert not is_text_part(a2a_part)
          _ = is_data_part(a2a_part)


async def test_multiple_blocks() -> None:
  """Verifies separation when an LLM response has multiple A2UI blocks."""
  multi_text = (
      f"First analysis:\n\n{TEMPLATE_1_JSON}\n\nMiddle"
      f" commentary:\n\n{TEMPLATE_1_JSON}\n\nFinal conclusion."
  )
  resp = adk_llm_response.LlmResponse(
      content=types.Content(
          parts=[types.Part.from_text(text=multi_text)],
          role="model",
      )
  )
  processed = await separate_a2ui_data_from_text(None, resp)
  parts = processed.content.parts
  assert len(parts) == 5
  assert parts[0].text == "First analysis:"
  assert parts[1].inline_data.mime_type == A2UI_STREAM_MIME_TYPE
  assert parts[2].text == "Middle commentary:"
  assert parts[3].inline_data.mime_type == A2UI_STREAM_MIME_TYPE
  assert parts[4].text == "Final conclusion."


async def test_invalid_a2ui_rejection() -> None:
  """Verifies malformed A2UI JSON is rejected and kept as plain text."""
  invalid_a2ui = """```json
[
  {
    "version": "1.0",
    "invalidMessageType": {
      "foo": "bar"
    }
  }
]
```"""
  text_with_invalid = f"Intro text.\n\n{invalid_a2ui}\n\nOutro text."
  resp = adk_llm_response.LlmResponse(
      content=types.Content(
          parts=[types.Part.from_text(text=text_with_invalid)],
          role="model",
      )
  )
  processed = await separate_a2ui_data_from_text(None, resp)
  parts = processed.content.parts
  assert len(parts) == 1
  assert parts[0].inline_data is None
  assert "invalidMessageType" in parts[0].text


def test_direct_validation() -> None:
  """Verifies direct A2UI v1.0 schema validation on valid & invalid payloads."""
  clean_json_str = (
      TEMPLATE_1_JSON.strip()
      .removeprefix("```json")
      .removesuffix("```")
      .strip()
  )
  valid_data = json.loads(clean_json_str)
  validate_a2ui_payload(valid_data)

  invalid_cases = [
      [{"version": "1.0", "unsupportedMessage": {"surfaceId": "surf1"}}],
      # Legacy v0.9 version must be rejected under v1.0 validation.
      [
          {
              "version": "v0.9",
              "createSurface": {
                  "surfaceId": "surf1",
                  "catalogId": COMPOSITE_CATALOG_URL,
              },
          }
      ],
      # Removed v0.9 `theme` property on createSurface must be rejected.
      [
          {
              "version": "1.0",
              "createSurface": {
                  "surfaceId": "surf1",
                  "catalogId": COMPOSITE_CATALOG_URL,
                  "theme": {"primaryColor": "#0b57d0"},
              },
          }
      ],
      # Reserved component name `Surface` must be rejected in v1.0.
      [
          {
              "version": "1.0",
              "updateComponents": {
                  "surfaceId": "surf1",
                  "components": [{"id": "root", "component": "Surface"}],
              },
          }
      ],
      # Missing required `value` key in v1.0 updateDataModel must be rejected.
      [{"version": "1.0", "updateDataModel": {"surfaceId": "surf1"}}],
  ]
  for invalid_payload in invalid_cases:
    try:
      validate_a2ui_payload(invalid_payload)
      raise AssertionError(
          f"Expected validation to fail for payload: {invalid_payload!r}"
      )
    except ValueError:
      pass


def test_macro_conformance_behaviors() -> None:
  """Verifies @macro A2UI v1.0 schema generation and MacroExpander lowering."""

  @macro
  def LabeledCard(  # pylint: disable=invalid-name
      title: DynamicString,
      body: Child,
      action_event: Action = Action(event=ActionEvent(name="defaultClick")),
  ) -> Card:
    """Renders a card with a title header and a single child slot.

    Args:
      title: Card header text or binding.
      body: Child component rendered inside the card body.
      action_event: Action triggered by the footer button.
    """
    if isinstance(action_event, str):
      action_event = Action(event=ActionEvent(name=action_event))
    return Card(
        accessibility=AccessibilityAttributes(
            label="Labeled card", live="polite"
        ),
        metadata={"source": "macro-test"},
        child=Column(
            children=[
                Text(text=title, variant="body"),
                body,
                Button(
                    child=Text(text="Continue"),
                    action=action_event,
                    variant="primary",
                ),
            ]
        ),
    )

  base_catalog = {
      "protocolVersion": "1.0",
      "catalogId": "https://a2ui.org/specification/v1_0/basic_catalog.json",
      "components": {
          "Text": {"type": "object"},
          "Column": {"type": "object"},
          "Card": {"type": "object"},
          "Button": {"type": "object"},
      },
  }
  expander = MacroExpander(macros=[LabeledCard], catalog=base_catalog)

  inf_catalog = expander.transform_to_inference_catalog(
      passthrough_components=["Text"]
  )
  assert inf_catalog["protocolVersion"] == "1.0"
  assert set(inf_catalog["components"].keys()) == {"Text", "LabeledCard"}

  envelope = {
      "version": "1.0",
      "updateComponents": {
          "surfaceId": "main",
          "components": [
              {
                  "component": "Text",
                  "id": "ext_body",
                  "text": "External body content",
              },
              {
                  "component": "LabeledCard",
                  "id": "card_1",
                  "title": {"@path": "/card/title"},
                  "body": "ext_body",
                  "action_event": {
                      "functionCall": {
                          "@call": "openUrl",
                          "args": {"url": "https://a2ui.org"},
                      }
                  },
              },
          ],
      },
  }
  lowered = expander.transform_to_transport(envelope)
  comps = lowered["updateComponents"]["components"]
  comp_by_id = {c["id"]: c for c in comps}
  assert "card_1" in comp_by_id
  assert comp_by_id["card_1"]["component"] == "Card"
  assert comp_by_id["card_1"]["@accessibility"]["live"] == "polite"
  assert comp_by_id["card_1"]["@metadata"] == {"source": "macro-test"}
  assert sum(1 for c in comps if c["id"] == "ext_body") == 1
  bound_texts = [
      c for c in comps if c["component"] == "Text" and isinstance(c["text"], dict)
  ]
  assert bound_texts and bound_texts[0]["text"] == {"@path": "/card/title"}
  btn_nodes = [c for c in comps if c["component"] == "Button"]
  assert btn_nodes[0]["action"]["functionCall"]["@call"] == "openUrl"
  assert "returnType" not in btn_nodes[0]["action"]["functionCall"]

  # Verify inline v1.0 createSurface.components macro expansion as well.
  inline_surface = {
      "version": "1.0",
      "createSurface": {
          "surfaceId": "inline-surf",
          "catalogId": base_catalog["catalogId"],
          "components": [
              {
                  "component": "Text",
                  "id": "inline_body",
                  "text": "Inline body",
              },
              {
                  "component": "LabeledCard",
                  "id": "root",
                  "title": {"@path": "/inline/title"},
                  "body": "inline_body",
              },
          ],
      },
  }
  lowered_inline = expander.transform_to_transport(inline_surface)
  inline_comps = lowered_inline["createSurface"]["components"]
  assert any(c["id"] == "root" and c["component"] == "Card" for c in inline_comps)
  assert not any(c["component"] == "LabeledCard" for c in inline_comps)


async def test_demo_scenario_1_and_a2ui_integration() -> None:
  """Verifies Demo Scenario 1, TrendExplanationCanvas, and A2UI harness."""
  # 1. Verify Demo Scenario 1 catalog & 40 ranked social posts
  assert len(EXPLORE_TRENDS_CATALOG) == 10
  trend_names = [t["name"] for t in EXPLORE_TRENDS_CATALOG]
  assert "Lego Dragon Ball Shenron Set" in trend_names
  assert "FAA Nationwide Ground Stop" in trend_names
  assert "Two Types of Texters Hook" in trend_names

  assert len(SCENARIO_1_SOCIAL_POSTS) == 40
  assert SCENARIO_1_SOCIAL_POSTS[0]["creator"] == "Saiyan Boots"
  assert SCENARIO_1_SOCIAL_POSTS[0]["views"] == "1.08M views"
  assert SCENARIO_1_SOCIAL_POSTS[1]["creator"] == "De toys"
  assert SCENARIO_1_SOCIAL_POSTS[1]["views"] == "850K views"
  assert SCENARIO_1_SOCIAL_POSTS[2]["creator"] == "ZORK"
  assert SCENARIO_1_SOCIAL_POSTS[2]["views"] == "443K views"
  assert SCENARIO_1_SOCIAL_POSTS[3]["creator"] == "Firan Bricks"
  assert SCENARIO_1_SOCIAL_POSTS[3]["views"] == "326K views"
  assert SCENARIO_1_SOCIAL_POSTS[4]["creator"] == "Marvin7"
  assert SCENARIO_1_SOCIAL_POSTS[4]["views"] == "217K views"

  assert len(SCENARIO_1_VOLUME_POINTS) == 31
  processing_pts = [
      pt for pt in SCENARIO_1_VOLUME_POINTS if pt["status"] == "Processing"
  ]
  assert len(processing_pts) == 3

  # 2. Verify TrendExplanationCanvas macro expansion & validation
  expander = get_campaign_studio_expander()
  assert "TrendExplanationCanvas" in expander.macro_names
  assert "CampaignStudioShell" in expander.macro_names
  assert len(expander.macro_names) == len(CAMPAIGN_STUDIO_MACROS)

  inf_cat = get_campaign_studio_inference_catalog()
  assert "TrendExplanationCanvas" in inf_cat["components"]
  assert "CampaignStudioShell" in inf_cat["components"]

  raw_scenario_1 = json.loads(
      TREND_EXPLANATION_MACRO_TEMPLATE_JSON.strip()
      .removeprefix("```json")
      .removesuffix("```")
      .strip()
  )
  lowered_scenario_1 = expander.transform_to_transport(raw_scenario_1)
  validate_a2ui_payload(lowered_scenario_1)
  s1_comps = lowered_scenario_1[1]["updateComponents"]["components"]
  assert len(s1_comps) > 30
  assert s1_comps[-1]["id"] == "root"
  assert s1_comps[-1]["component"] == "Canvas"
  s1_wire_str = json.dumps(lowered_scenario_1)
  assert '"@path"' in s1_wire_str
  assert '"borderBottom"' not in s1_wire_str

  # 3. Verify Scenario 1 prompt routing & click_trend inbound A2UI action
  s1_turn = await process_campaign_prompt(
      "Tell me more about the trend Lego Dragon Ball Shenron Set",
      use_live_gemini=False,
  )
  assert s1_turn["active_macro"] == "TrendExplanationCanvas"
  assert (
      s1_turn["reply"]
      == "Of course. Here is an analysis of the Lego Dragon Ball Shenron Set"
      " trend."
  )
  assert s1_turn["profile"]["trend_name"] == "Lego Dragon Ball Shenron Set"
  assert len(s1_turn["profile"]["sources"]) == 6
  assert len(s1_turn["profile"]["social_posts"]) == 40
  assert len(s1_turn["adk_parts_summary"]) == 3

  # Verify no source or video links to an ungrounded root homepage
  assert not is_grounded_deep_url("https://www.theverge.com/")
  assert not is_grounded_deep_url("https://www.forbes.com")
  assert not is_grounded_deep_url("https://www.youtube.com")
  assert not is_grounded_deep_url("https://www.tiktok.com")
  for src in s1_turn["profile"]["sources"]:
    assert is_grounded_deep_url(src["url"]), f"Ungrounded source: {src['url']}"
  for vid in s1_turn["profile"]["top_youtube_videos"]:
    assert is_exact_video_url(vid["url"]), f"Non-video URL: {vid['url']}"
    assert vid["thumbnail_url"].startswith("https://i.ytimg.com/vi/")
  for post in s1_turn["profile"]["social_posts"]:
    assert is_exact_video_url(post["url"]), f"Non-video post URL: {post['url']}"
    assert post["thumbnail_url"].startswith("https://i.ytimg.com/vi/")

  click_turn = await process_campaign_prompt(
      "Tell me more about the trend Lego Dragon Ball Shenron Set",
      use_live_gemini=False,
      a2ui_action={
          "name": "click_trend",
          "surfaceId": "explore-trends-surface",
          "sourceComponentId": "trend_card_lego_dragon_ball_shenron_set",
          "context": {"trend_name": "Lego Dragon Ball Shenron Set"},
      },
  )
  assert click_turn["a2ui_protocol"]["inbound_a2ui_action"].startswith(
      INBOUND_UI_ACTION_PREFIX
  )
  assert '"name":"click_trend"' in (
      click_turn["a2ui_protocol"]["inbound_a2ui_action"]
  )

  # 4. Verify 6-Tab CampaignStudioShell & Marketing Orchestrator
  raw_studio = json.loads(
      CAMPAIGN_STUDIO_MACRO_TEMPLATE_JSON.strip()
      .removeprefix("```json")
      .removesuffix("```")
      .strip()
  )
  emitted_studio = emit_a2ui(a2ui_json=raw_studio)
  assert emitted_studio["status_message"] == EMIT_A2UI_SUCCESS
  assert emitted_studio["mime_type"] == A2UI_STREAM_MIME_TYPE
  assert emitted_studio["component_count"] > 40

  orchestrator = create_marketing_orchestrator()
  subagent_names = [t.agent.name for t in orchestrator.tools]
  assert set(subagent_names) == {
      "TrendExplorer",
      "PersonaResearcher",
      "AssetGenerator",
      "AssetReviewer",
      "CampaignOptimizer",
      "AssetUploader",
  }

  # 5. Verify A2UI capability metadata sync, emit_a2ui file & A2aTaskBridge.
  with tempfile.NamedTemporaryFile(
      mode="w", suffix=".json", delete=False
  ) as tmp_meta:
    meta_path = tmp_meta.name
  try:
    synced_meta = sync_a2ui_metadata_file(
        catalog_ids=[COMPOSITE_CATALOG_URL],
        surfaces={"trend-explanation-surface": {"active_tab_index": 1}},
        metadata_path=meta_path,
    )
    assert synced_meta["clientCapabilities"]["1.0"]["supportedCatalogIds"] == [
        COMPOSITE_CATALOG_URL
    ]
    assert synced_meta["clientDataModel"]["version"] == "1.0"
    assert synced_meta["a2ui"]["supportedCatalogIds"] == [COMPOSITE_CATALOG_URL]
    read_back = read_a2ui_metadata_file(metadata_path=meta_path)
    assert (
        read_back["a2ui"]["clientDataModel"]["surfaces"][
            "trend-explanation-surface"
        ]["active_tab_index"]
        == 1
    )
  finally:
    if os.path.exists(meta_path):
      os.remove(meta_path)

  with tempfile.NamedTemporaryFile(
      mode="w", suffix=".json", delete=False
  ) as tmp_a2ui:
    json.dump(raw_scenario_1, tmp_a2ui)
    tmp_a2ui_path = tmp_a2ui.name
  try:
    emitted_file = emit_a2ui(a2ui_json_file=tmp_a2ui_path)
    assert emitted_file["status_message"] == EMIT_A2UI_SUCCESS
    assert emitted_file["component_count"] == len(s1_comps)
  finally:
    if os.path.exists(tmp_a2ui_path):
      os.remove(tmp_a2ui_path)

  action_step = build_a2ui_action_step(
      action_name="saveTrendToSources",
      surface_id="trend-explanation-surface",
      source_component_id="root__materialbutton_1",
      context={"trend_name": "Lego Dragon Ball Shenron Set"},
  )
  assert action_step["payload"]["version"] == "1.0"
  assert action_step["payload"]["action"]["timestamp"].endswith("Z")
  assert action_step["text"].startswith(INBOUND_UI_ACTION_PREFIX)
  converted_text = convert_a2ui_document_to_text(
      json.dumps(action_step["payload"]).encode("utf-8")
  )
  assert converted_text.startswith(INBOUND_UI_ACTION_PREFIX)

  ref_dep = REFERENCE_DEPLOYMENTS["default"]
  task_batch = A2aTaskBridge.build_create_task_batch(
      project_id=ref_dep["project_id"],
      location=ref_dep["location"],
      agent_id=ref_dep["agent_id"],
      prompt="Tell me more about the trend Lego Dragon Ball Shenron Set",
  )
  assert (
      task_batch["assigned_agent"]
      == "projects/example-marketing-project/locations/us-central1/agents/marketing-campaign-agent"
  )
  assert DEFAULT_GEMINI_FLASH_MODEL in GEMINI_MODEL_CASCADE

  # 6. Verify arbitrary non-Shenron trends work dynamically
  switch_turn = await process_campaign_prompt(
      "Analyze the Nintendo Switch 2 reveal trend",
      use_live_gemini=False,
  )
  assert switch_turn["active_macro"] == "TrendExplanationCanvas"
  assert "Nintendo Switch 2" in switch_turn["profile"]["trend_name"]
  assert "Nintendo" in switch_turn["profile"]["top_youtube_videos"][0]["title"]
  assert "Lego" not in switch_turn["profile"]["sources"][0]["title"]
  assert len(switch_turn["profile"]["social_posts"]) == 40
  assert (
      "Nintendo Switch 2" in switch_turn["profile"]["social_posts"][0][
          "caption"
      ]
  )

  stanley_turn = await process_campaign_prompt(
      "Tell me about the Stanley Quencher Winter Drop trend",
      use_live_gemini=False,
  )
  assert "Stanley Quencher" in stanley_turn["profile"]["trend_name"]
  assert "Stanley" in stanley_turn["profile"]["sources"][0]["chip_label"]


async def test_demo_scenario_2_asset_studio() -> None:
  """Verifies Demo Scenario 2 (Creative Asset Studio), AssetStudioCanvas, and grounding."""
  expander = get_campaign_studio_expander()
  assert "AssetStudioCanvas" in expander.macro_names
  inf_cat = get_campaign_studio_inference_catalog()
  assert "AssetStudioCanvas" in inf_cat["components"]

  s2 = await interactive_demo.process_asset_studio_prompt(
      prompt=(
          "Generate a set of assets for a Demand Gen single image ad to"
          " promote Labubu 2027 Launch for Ads following the Brand Guidelines"
          " and using the selected Templates and References."
      ),
      ad_format="Demand Gen (single image)",
      brand_guideline="Ads",
      language="English (US)",
      use_live_gemini=False,
  )
  assert s2["active_macro"] == "AssetStudioCanvas"
  assert s2["subject"] == "Labubu 2027 Launch"
  assert s2["expanded_count"] > 15
  validate_a2ui_payload(s2["expanded_payload"])
  assert len(s2["ad_formats"]) == 15
  assert len(s2["brand_guidelines"]) == 20
  assert len(s2["supported_languages"]) == 82
  assert len(s2["variants"]) == 10
  assert {v["kind"] for v in s2["variants"]} == {"image", "video", "text"}
  assert len(s2["compliance_checks"]) == 12
  critical_checks = [
      c for c in s2["compliance_checks"] if c["status"] == "Critical"
  ]
  suggestion_checks = [
      c for c in s2["compliance_checks"] if c["status"] == "Suggestion"
  ]
  aligned_checks = [
      c for c in s2["compliance_checks"] if c["status"] == "Aligned"
  ]
  assert len(critical_checks) == 3
  assert len(suggestion_checks) == 2
  assert len(aligned_checks) == 7
  for chk in s2["compliance_checks"]:
    assert is_grounded_deep_url(
        chk["source_url"]
    ), f"Ungrounded compliance source URL: {chk['source_url']}"


def test_model_catalog_and_cascade() -> None:
  """Verifies latest Gemini, Imagen/Gemini Image, and Veo model selection."""
  cascade = deploy_agent.resolve_model_cascade(
      "gemini-4-custom-preview",
      "GEMINI_MODEL",
      deploy_agent.GEMINI_MODEL_CASCADE,
  )
  assert cascade[0] == "gemini-4-custom-preview"
  assert "gemini-3.8-flash" in cascade
  assert "gemini-2.5-flash" in cascade
  assert len(cascade) == len(set(cascade))

  catalog = deploy_agent.get_available_model_catalog()
  gemini_ids = {item["id"] for item in catalog["gemini"]}
  image_ids = {item["id"] for item in catalog["image"]}
  veo_ids = {item["id"] for item in catalog["veo"]}
  assert "gemini-3.8-flash" in gemini_ids
  assert "gemini-4-hydrogen" in gemini_ids
  assert "gemini-4-carbon" in gemini_ids
  assert "gemini-3.1-flash-image" in image_ids
  assert "gemini-3-pro-image" in image_ids
  assert "imagen-4.0-generate-001" in image_ids
  assert "veo-3.1-fast-generate-001" in veo_ids
  assert "veo-3.1-generate-001" in veo_ids
  assert catalog["defaults"]["gemini"]
  assert catalog["defaults"]["image"]
  assert catalog["defaults"]["veo"]

  prev_env = os.environ.get("IMAGEN_MODEL")
  try:
    os.environ["IMAGEN_MODEL"] = "imagen-4.0-ultra-custom"
    env_catalog = deploy_agent.get_available_model_catalog()
    assert env_catalog["defaults"]["image"] == "imagen-4.0-ultra-custom"
    assert env_catalog["image"][0]["id"] == "imagen-4.0-ultra-custom"
  finally:
    if prev_env is None:
      os.environ.pop("IMAGEN_MODEL", None)
    else:
      os.environ["IMAGEN_MODEL"] = prev_env


def test_deploy_dry_run_spec() -> None:
  """Verifies deploy_agent `--dry_run` manifest, AgentCard, and extra_packages."""
  spec = deploy_agent.build_deployment_spec(
      project="demo-project",
      location="us-central1",
      staging_bucket="gs://demo-project-staging",
  )
  assert spec["orchestrator_name"] == "MarketingOrchestrator"
  assert spec["orchestrator_model"] == deploy_agent.DEFAULT_GEMINI_FLASH_MODEL
  assert "default_models" in spec
  assert len(spec["subagents"]) == 6
  assert "TrendExplanationCanvas" in spec["registered_macros"]
  assert "AssetStudioCanvas" in spec["registered_macros"]
  assert "CampaignStudioShell" in spec["registered_macros"]
  assert spec["catalog_url"] == COMPOSITE_CATALOG_URL
  assert "a2ui_macros.py" in spec["extra_packages"]
  if deploy_agent.HAVE_VERTEX_REASONING_ENGINE:
    assert spec["a2a_agent_ready"]

  custom_spec = deploy_agent.build_deployment_spec(
      project="demo-project",
      location="us-central1",
      staging_bucket="gs://demo-project-staging",
      model="gemini-3.1-pro-preview",
  )
  assert custom_spec["orchestrator_model"] == "gemini-3.1-pro-preview"


def test_interactive_demo_http_endpoints() -> None:
  """Verifies live HTTP routes (/, /api/payload, /api/chat, /api/asset_studio)."""
  server = http.server.ThreadingHTTPServer(
      ("127.0.0.1", 0), interactive_demo.InteractiveDemoHandler
  )
  port = server.server_address[1]
  thread = threading.Thread(target=server.serve_forever, daemon=True)
  thread.start()
  base_url = f"http://127.0.0.1:{port}"
  try:
    with urllib.request.urlopen(f"{base_url}/", timeout=10) as resp:
      assert resp.status == 200
      html_body = resp.read().decode("utf-8")
      assert "Campaign Studio" in html_body
      assert "function renderSixTabCampaignStudio(" in html_body
      assert "backendStatusBadge" in html_body
      assert "exploreGeminiModelSelect" in html_body
      assert "splitGeminiModelSelect" in html_body
      assert "s2GeminiModelSelect" in html_body
      assert "s2ImageModelSelect" in html_body
      assert "s2VeoModelSelect" in html_body
      assert "s2LiveVeoToggle" in html_body

    with urllib.request.urlopen(f"{base_url}/api/payload", timeout=10) as resp:
      assert resp.status == 200
      payload = json.loads(resp.read().decode("utf-8"))
      assert payload["active_macro"] == "TrendExplanationCanvas"
      assert "backend_mode" in payload
      assert "model_catalog" in payload
      assert "selected_models" in payload
      assert "asset_studio_bundle" in payload

    chat_req = urllib.request.Request(
        f"{base_url}/api/chat",
        data=json.dumps({
            "prompt": "Analyze the Matcha Espresso Tonic trend",
            "use_live_gemini": True,
            "gemini_model": "gemini-3.1-pro-preview",
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(chat_req, timeout=15) as resp:
      assert resp.status == 200
      chat_data = json.loads(resp.read().decode("utf-8"))
      assert chat_data["active_macro"] == "TrendExplanationCanvas"
      assert chat_data["profile"]["trend_name"] == "Matcha Espresso Tonic"
      assert chat_data["selected_models"]["gemini"] == "gemini-3.1-pro-preview"
      assert "model_catalog" in chat_data
      assert chat_data["backend_mode"] in (
          "demo_fallback",
          "live_gemini",
          "live_gemini_error",
      )
      assert chat_data["backend_notice"]
      validate_a2ui_payload(chat_data["expanded_payload"])

    brief_req = urllib.request.Request(
        f"{base_url}/api/chat",
        data=json.dumps({
            "prompt": "Draft a campaign brief for Matcha Espresso Tonic",
            "use_live_gemini": False,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(brief_req, timeout=15) as resp:
      assert resp.status == 200
      brief_data = json.loads(resp.read().decode("utf-8"))
      assert brief_data["active_macro"] == "CreativeBriefCard"
      validate_a2ui_payload(brief_data["expanded_payload"])

    s2_req = urllib.request.Request(
        f"{base_url}/api/asset_studio",
        data=json.dumps({
            "prompt": (
                "Generate Demand Gen single image assets for Labubu 2027 Launch"
            ),
            "ad_format": "Demand Gen (single image)",
            "brand_guideline": "Ads",
            "language": "English (US)",
            "use_live_gemini": False,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(s2_req, timeout=15) as resp:
      assert resp.status == 200
      s2_data = json.loads(resp.read().decode("utf-8"))
      assert s2_data["active_macro"] == "AssetStudioCanvas"
      assert len(s2_data["variants"]) == 10
      assert len(s2_data["compliance_checks"]) == 12
      validate_a2ui_payload(s2_data["expanded_payload"])

    s2_custom_req = urllib.request.Request(
        f"{base_url}/api/asset_studio",
        data=json.dumps({
            "prompt": "Generate Demand Gen ads for Matcha Espresso Tonic",
            "ad_format": "Demand Gen (single image)",
            "brand_guideline": "Ads",
            "language": "English (US)",
            "use_live_gemini": True,
            "gemini_model": "gemini-3.1-pro-preview",
            "image_model": "gemini-3-pro-image",
            "veo_model": "veo-3.1-generate-001",
            "enable_live_veo": False,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(s2_custom_req, timeout=15) as resp:
      assert resp.status == 200
      s2_custom = json.loads(resp.read().decode("utf-8"))
      assert s2_custom["active_macro"] == "AssetStudioCanvas"
      assert s2_custom["subject"] == "Matcha Espresso Tonic"
      assert s2_custom["selected_models"]["gemini"] == "gemini-3.1-pro-preview"
      assert s2_custom["selected_models"]["image"] == "gemini-3-pro-image"
      assert s2_custom["selected_models"]["veo"] == "veo-3.1-generate-001"
      assert "model_catalog" in s2_custom
      assert s2_custom["backend_mode"] in (
          "demo_fallback",
          "live_gemini",
          "live_gemini_error",
      )
      validate_a2ui_payload(s2_custom["expanded_payload"])
  finally:
    server.shutdown()
    server.server_close()


def main() -> None:
  asyncio.run(test_basic_separation())
  asyncio.run(test_multiple_blocks())
  asyncio.run(test_invalid_a2ui_rejection())
  test_direct_validation()
  test_macro_conformance_behaviors()
  asyncio.run(test_demo_scenario_1_and_a2ui_integration())
  asyncio.run(test_demo_scenario_2_asset_studio())
  test_model_catalog_and_cascade()
  test_deploy_dry_run_spec()
  test_interactive_demo_http_endpoints()
  print("\n=== All Scenario 1 & 2 and A2UI v1.0 Macro Tests Passed! ===")


if __name__ == "__main__":
  main()
