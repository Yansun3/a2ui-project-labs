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

"""Local A2UI v1.0 Macro Preview, Express DSL & Wire Inspector HTTP server.

The embedded UI is a lightweight, DOM-safe local preview (using `createElement`,
`textContent`, `addEventListener`, and strict `http:`/`https:` URL checks) that
walks the lowered `expanded_messages` tree from `"root"`, renders the composite
catalog primitives used by the sample, and maintains a live client-side data
model so two-way `@path` bindings (`MaterialSlider`, `MaterialChips`,
`MaterialTabs`) and `formatString` labels update interactively.

Important: This is a lightweight local preview and wire inspector—full native
Angular Material rendering requires a compliant A2UI v1.0 host implementing the
composite catalog (such as Gemini Enterprise).

Security defaults:
- Binds `127.0.0.1` by default (pass `--host` to opt in to other interfaces).
- Same-origin only (no wildcard CORS header).
- Caps POST request bodies at 1 MiB (`MAX_BODY_BYTES`) and sets
  `close_connection = True` before replying HTTP `413`.
- Defaults `use_live_gemini` to `False` (no paid API calls unless opted in).
- Rejects `use_remote_stream_assist` requests with HTTP `403`.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Callable, Mapping, Sequence
import http.server
import json
import os
import threading
from typing import Any, Optional

from a2ui.utils import RendererState

import a2ui_macros
import deploy_agent

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8895
MAX_BODY_BYTES = 1_048_576  # 1 MiB


# ---------------------------------------------------------------------------
# Sample fixture data (kept strictly outside `a2ui_macros.py` reusable macros)
# ---------------------------------------------------------------------------

_SAMPLE_MMM_CHANNELS: list[dict[str, Any]] = [
    {
        "channel": "YouTube Shorts",
        "current_pct": 30,
        "recommended_pct": 40,
        "current_roas": "3.8x",
        "projected_roas": "4.6x",
    },
    {
        "channel": "Demand Gen",
        "current_pct": 25,
        "recommended_pct": 30,
        "current_roas": "3.4x",
        "projected_roas": "4.1x",
    },
    {
        "channel": "Search",
        "current_pct": 30,
        "recommended_pct": 20,
        "current_roas": "4.0x",
        "projected_roas": "4.2x",
    },
    {
        "channel": "Display",
        "current_pct": 15,
        "recommended_pct": 10,
        "current_roas": "2.1x",
        "projected_roas": "2.5x",
    },
]

_SAMPLE_VARIANTS: list[dict[str, Any]] = [
    {
        "name": "Landscape Hero",
        "ratio": "1.91:1",
        "dimensions": "1200 x 628",
        "status": "Suggestion",
        "notes": "Keep headline inside 12% outer safe zone.",
    },
    {
        "name": "Square Feed",
        "ratio": "1:1",
        "dimensions": "1200 x 1200",
        "status": "Aligned",
        "notes": "Centered focal subject with high contrast.",
    },
    {
        "name": "Vertical Social",
        "ratio": "4:5",
        "dimensions": "960 x 1200",
        "status": "Aligned",
        "notes": "Balanced margin above CTA bar.",
    },
    {
        "name": "Shorts & Stories",
        "ratio": "9:16",
        "dimensions": "1080 x 1920",
        "status": "Critical",
        "notes": "Sample fixture: verify superlative claim before launch.",
    },
]

_SAMPLE_COMPLIANCE_CHECKS: list[dict[str, Any]] = [
    {
        "dimension": "Claim Substantiation",
        "category": "Legal",
        "status": "Critical",
        "finding": "Sample fixture: avoid absolute superlatives without cited proof.",
        "remediation": "Replace absolute claim with verifiable product phrasing.",
    },
    {
        "dimension": "Safe-Zone Margins",
        "category": "Quality",
        "status": "Suggestion",
        "finding": "Bottom text sits near the 9:16 overlay region.",
        "remediation": "Preserve 15% bottom margin for platform UI chrome.",
    },
    {
        "dimension": "Brand Voice & Tone",
        "category": "Brand",
        "status": "Aligned",
        "finding": "Clear, customer-focused copy aligned with guidelines.",
        "remediation": "None required.",
    },
]


def route_macro_for_prompt(prompt: str, override: str = "") -> str:
    """Routes a marketing prompt to one of the registered A2UI v1.0 macros."""
    if override in a2ui_macros.MACRO_NAMES:
        return override
    lower = prompt.strip().lower()
    if any(
        kw in lower
        for kw in (
            "asset studio",
            "demand gen",
            "compliance",
            "remix",
            "variant",
            "creative review",
        )
    ):
        return "AssetStudioCanvas"
    if any(
        kw in lower for kw in ("6-tab", "campaign studio", "full campaign", "workspace")
    ):
        return "CampaignStudioShell"
    if any(kw in lower for kw in ("mmm", "budget", "roas", "optimize", "mix")):
        return "CampaignOptimizationPanel"
    if any(kw in lower for kw in ("persona", "audience segment")):
        return "PersonaInsightsCard"
    if any(kw in lower for kw in ("brief", "deliverable", "kpi")):
        return "CreativeBriefCard"
    if any(kw in lower for kw in ("top trends", "explore trends", "gallery")):
        return "TopTrendsBoard"
    return "TrendExplanationCanvas"


def build_preset_macro_turn(
    macro_name: str, prompt: str = ""
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Returns `(macro_component, initial_data_model)` for offline deterministic runs."""
    topic = prompt.strip()[:80] or "LEGO Icons Dragon Ball Shenron Set"

    if macro_name == "AssetStudioCanvas":
        return (
            {
                "id": "root",
                "component": "AssetStudioCanvas",
                "campaign_name": f"Demand Gen · Creative Asset Studio ({topic})",
                "ad_format": "Demand Gen (single image)",
                "brand_guideline": "Core Brand Guidelines",
                "language": "English (US)",
                "headline": "Build Stories That Stand Out",
                "description": (
                    "Reach high-intent audiences with multi-ratio Demand Gen variants"
                    " audited against brand, legal, and safe-zone guidelines."
                ),
                "compliance_summary": "1 Critical · 1 Suggestion · 1 Aligned",
                "version_number": 1,
                "tab_path": "/asset_studio/active_tab",
                "variants": _SAMPLE_VARIANTS,
                "compliance_checks": _SAMPLE_COMPLIANCE_CHECKS,
            },
            {"/asset_studio/active_tab": 0},
        )
    if macro_name == "CampaignStudioShell":
        return (
            {
                "id": "root",
                "component": "CampaignStudioShell",
                "campaign_title": f"Q4 Launch · {topic}",
                "campaign_subtitle": (
                    "End-to-end A2UI v1.0 workspace composed from stage macros."
                ),
                "plan_status": "In Review",
                "tab_path": "/studio/active_tab",
                "budget_path": "/mmm/total_budget_k",
                "projected_roas_label": "4.2x",
                "readiness_pct": 75,
                "spotlight_trend_id": "anchor-trend-1",
                "spotlight_trend_name": topic,
                "spotlight_trend_growth": "+240%",
                "spotlight_trend_summary": (
                    "Sustained unboxing and walkthrough velocity across creators."
                ),
                "persona_name": "Collector-Tier Enthusiasts (18-44)",
                "persona_share": "58% of target reach",
                "persona_channels": "YouTube, Shorts, Specialty Communities",
                "persona_motivation": "Limited-edition craftsmanship and nostalgia.",
                "persona_hook": "Display-grade detail built for lifelong fans.",
                "brief_objective": (
                    "Drive launch-week awareness and Demand Gen conversions."
                ),
                "brief_message": (
                    "Turn cultural momentum into high-intent product discovery."
                ),
                "brief_kpis": "4.2x ROAS, +18% branded search lift",
                "brief_deliverables": (
                    "4 aspect-ratio stills, 2 Shorts cutdowns, compliance audit log"
                ),
                "featured_asset_title": "Landscape Hero (1.91:1)",
                "featured_asset_format": "Demand Gen (1200 x 628)",
                "featured_asset_status": "Aligned",
                "featured_asset_url": "https://example.com/assets/hero-1200x628.png",
                "featured_asset_notes": "Cleared copy and safe-zone margin checks.",
                "mmm_channels": _SAMPLE_MMM_CHANNELS,
            },
            {"/studio/active_tab": 0, "/mmm/total_budget_k": 500},
        )
    if macro_name == "CampaignOptimizationPanel":
        return (
            {
                "id": "root",
                "component": "CampaignOptimizationPanel",
                "heading": f"MMM Budget Allocation · {topic}",
                "budget_path": "/mmm/total_budget_k",
                "channels": _SAMPLE_MMM_CHANNELS,
            },
            {"/mmm/total_budget_k": 500},
        )
    if macro_name == "TopTrendsBoard":
        return (
            {
                "id": "root",
                "component": "TopTrendsBoard",
                "heading": "Explore Breakout Trends",
                "subtitle": "Deterministic local sample ranked by relative growth.",
                "trends": [
                    {
                        "id": "shenron",
                        "title": "LEGO Icons Dragon Ball Shenron Set",
                        "category": "Collectibles",
                        "region": "Global",
                        "growth": "+240%",
                        "summary": (
                            "Debut collector collaboration sparking unboxing velocity."
                        ),
                    },
                    {
                        "id": "matcha-tonic",
                        "title": "Matcha Espresso Tonic",
                        "category": "Beverage",
                        "region": "US / JP",
                        "growth": "+185%",
                        "summary": (
                            "Layered café beverage recipe trending on short-form video."
                        ),
                    },
                ],
            },
            {},
        )
    if macro_name == "PersonaInsightsCard":
        return (
            {
                "id": "root",
                "component": "PersonaInsightsCard",
                "persona_name": "Collector-Tier Enthusiasts (18-44)",
                "audience_share": "58% of target reach",
                "channels": "YouTube, Shorts, Specialty Communities",
                "motivation": "Limited-edition craftsmanship and nostalgia.",
                "creative_hook": "Display-grade detail built for lifelong fans.",
            },
            {},
        )
    if macro_name == "CreativeBriefCard":
        return (
            {
                "id": "root",
                "component": "CreativeBriefCard",
                "brief_title": f"Master Campaign Brief · {topic}",
                "objective": "Drive launch-week awareness and qualified site visits.",
                "core_message": "Turn cultural momentum into high-intent conversion.",
                "kpis": "4.2x ROAS, +18% branded search lift, <1.8% bounce delta",
                "deliverables": (
                    "4 aspect-ratio stills, 2 Shorts cutdowns, compliance log"
                ),
            },
            {},
        )
    if macro_name == "CampaignOverviewBoard":
        return (
            {
                "id": "root",
                "component": "CampaignOverviewBoard",
                "campaign_title": f"Overview · {topic}",
                "plan_status": "Ready for Review",
                "total_budget_label": "$500K",
                "projected_roas_label": "4.2x",
                "spotlight_trend": f"Anchor momentum: {topic}",
                "readiness_pct": 72,
            },
            {},
        )
    if macro_name == "AssetApprovalCard":
        return (
            {
                "id": "root",
                "component": "AssetApprovalCard",
                "asset_title": "Landscape Hero (1.91:1)",
                "ad_format": "Demand Gen (1200 x 628)",
                "compliance_status": "Aligned",
                "preview_url": "https://example.com/assets/hero-1200x628.png",
                "notes": "Cleared copy and safe-zone margin checks.",
            },
            {},
        )
    if macro_name == "TrendInsightCard":
        return (
            {
                "id": "root",
                "component": "TrendInsightCard",
                "trend_id": "trend-spotlight",
                "trend_name": topic,
                "category": "Culture",
                "growth_badge": "+240%",
                "summary": "Sustained creator velocity across short- and long-form.",
            },
            {},
        )
    return (
        {
            "id": "root",
            "component": "TrendExplanationCanvas",
            "trend_name": topic,
            "growth_badge": "+240% search interest",
            "summary": (
                f"Deterministic sample analysis for '{topic}'. Enable live Gemini"
                " with GEMINI_API_KEY to stream real Express DSL output."
            ),
            "key_identifiers": "#BreakoutTrend, #CreatorWalkthrough, #FirstLook",
            "user_participation": (
                "Creators share hands-on reviews and side-by-side demos."
            ),
            "audience_profile": "Enthusiast communities and early adopters (18-44).",
            "timeline": "Early teasers 3 weeks ago; creator velocity peaking now.",
            "tab_path": "/trend/active_tab",
            "platform_path": "/trend/platform",
            "velocity_points": [18, 26, 35, 49, 64, 78, 86, 94, 91, 96],
            "top_videos": [{
                "title": f"{topic} — Hands-on First Look",
                "channel": "Sample Creator Studio",
                "views": "1.2M views",
                "url": "https://example.com/videos/hands-on-first-look",
            }],
            "sources": [{
                "publisher": "Example Industry Report",
                "title": f"Momentum tracker: {topic}",
                "url": "https://example.com/reports/trend-tracker",
            }],
            "social_posts": [
                {
                    "creator": "@sample_reviewer",
                    "platform": "YouTube",
                    "caption": f"Detailed breakdown of {topic}.",
                    "views": "840K",
                    "sentiment": "Positive",
                },
                {
                    "creator": "@shortform_trends",
                    "platform": "TikTok",
                    "caption": f"60-second look at why {topic} took off.",
                    "views": "1.4M",
                    "sentiment": "Positive",
                },
            ],
        },
        {"/trend/active_tab": 0, "/trend/platform": "all"},
    )


def build_preset_macro_component(macro_name: str, prompt: str = "") -> dict[str, Any]:
    """Returns just the deterministic 1-node macro component for `macro_name`."""
    component, _ = build_preset_macro_turn(macro_name, prompt)
    return component


class SurfaceSessionTracker:
    """Tracks per-session `RendererState` and enforces lifetime unique `surfaceId`s."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: dict[str, RendererState] = {}
        self._used_ids: dict[str, set[str]] = {}
        self._counter = 0

    def _allocate_id(self, used: set[str]) -> str:
        while True:
            self._counter += 1
            candidate = f"surface-{self._counter}"
            if candidate not in used:
                return candidate

    def get_state(self, session_id: str) -> RendererState:
        with self._lock:
            state = self._states.get(session_id)
            if state is None:
                state = RendererState([a2ui_macros.load_base_catalog()])
                self._states[session_id] = state
            return state

    def apply_component_turn(
        self,
        session_id: str,
        macro_component: Mapping[str, Any],
        *,
        initial_data: Optional[Mapping[str, Any]] = None,
        surface_id: Optional[str] = None,
        replace_surface: bool = False,
    ) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
        """Builds, lowers, validates, and commits one turn atomically to `RendererState`."""
        with self._lock:
            state = self._states.get(session_id)
            if state is None:
                state = RendererState([a2ui_macros.load_base_catalog()])
                self._states[session_id] = state
            used = self._used_ids.setdefault(session_id, set())
            active = set(state.surface_ids)

            messages: list[dict[str, Any]] = []
            if surface_id and surface_id in active:
                if replace_surface:
                    chosen_id = self._allocate_id(used | active)
                    messages.append({
                        "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                        "deleteSurface": {"surfaceId": surface_id},
                    })
                    messages.append({
                        "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                        "createSurface": {
                            "surfaceId": chosen_id,
                            "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
                            "sendDataModel": True,
                        },
                    })
                else:
                    chosen_id = surface_id
            else:
                if surface_id and surface_id not in used:
                    chosen_id = surface_id
                else:
                    chosen_id = self._allocate_id(used | active)
                messages.append({
                    "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                    "createSurface": {
                        "surfaceId": chosen_id,
                        "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
                        "sendDataModel": True,
                    },
                })

            messages.append({
                "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                "updateComponents": {
                    "surfaceId": chosen_id,
                    "components": [dict(macro_component)],
                },
            })
            for path, value in (initial_data or {}).items():
                messages.append({
                    "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                    "updateDataModel": {
                        "surfaceId": chosen_id,
                        "path": path,
                        "value": value,
                    },
                })

            validated = deploy_agent.lower_and_validate_messages(messages, state=state)
            used.add(chosen_id)
            return chosen_id, messages, validated

    def begin_live_turn(
        self,
        session_id: str,
        previous_id: Optional[str],
    ) -> tuple[str, list[dict[str, Any]]]:
        """Allocates a fresh surfaceId and deletes the prior active surface if needed."""
        with self._lock:
            state = self._states.get(session_id)
            if state is None:
                state = RendererState([a2ui_macros.load_base_catalog()])
                self._states[session_id] = state
            used = self._used_ids.setdefault(session_id, set())
            active = set(state.surface_ids)
            prelude = (
                [{
                    "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                    "deleteSurface": {"surfaceId": previous_id},
                }]
                if previous_id and previous_id in active
                else []
            )
            return self._allocate_id(used | active), prelude

    def apply_raw_macro_messages(
        self,
        session_id: str,
        macro_messages: Sequence[Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        """Lowers, validates, and commits Express-parsed macro messages to `RendererState`."""
        with self._lock:
            state = self._states.get(session_id)
            if state is None:
                state = RendererState([a2ui_macros.load_base_catalog()])
                self._states[session_id] = state
            used = self._used_ids.setdefault(session_id, set())
            validated = deploy_agent.lower_and_validate_messages(
                macro_messages, state=state
            )
            for msg in validated:
                if "createSurface" in msg:
                    used.add(msg["createSurface"]["surfaceId"])
            return validated


INSPECTOR_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Campaign Studio · A2UI v1.0 Preview &amp; Wire Inspector</title>
  <style>
    :root { --bg:#f8f9fa; --card:#fff; --ink:#1f1f1f; --muted:#5f6368; --border:#dadce0; --accent:#0b57d0; --chip:#e8f0fe; }
    * { box-sizing: border-box; }
    body { font-family: system-ui, -apple-system, Roboto, sans-serif; margin: 0; background: var(--bg); color: var(--ink); }
    header { background: var(--card); border-bottom: 1px solid var(--border); padding: 12px 20px; display: flex; justify-content: space-between; align-items: center; gap: 12px; }
    .notice { background: #e8f1ff; color: #0842a0; padding: 8px 20px; font-size: 13px; border-bottom: 1px solid #c2dbff; }
    main { display: grid; grid-template-columns: 340px 1fr; gap: 16px; padding: 16px 20px; max-width: 1480px; margin: 0 auto; }
    .panel { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
    label { font-size: 12px; font-weight: 600; color: var(--muted); display: block; margin-bottom: 4px; }
    textarea, select, button { font: inherit; }
    textarea, select { width: 100%; padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; }
    button.primary { background: var(--accent); color: #fff; border: none; border-radius: 8px; padding: 8px 14px; font-weight: 600; cursor: pointer; }
    button.secondary { background: #fff; color: var(--ink); border: 1px solid var(--border); border-radius: 8px; padding: 6px 10px; cursor: pointer; font-size: 12px; }
    button.secondary.active { background: var(--chip); border-color: var(--accent); color: var(--accent); font-weight: 600; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .stats { display: flex; flex-wrap: wrap; gap: 12px; font-size: 13px; color: var(--muted); }
    .tabs { display: flex; flex-wrap: wrap; gap: 8px; border-bottom: 1px solid var(--border); padding-bottom: 8px; }
    pre { background: #1e1e1e; color: #e8eaed; padding: 12px; border-radius: 8px; overflow: auto; max-height: 58vh; font-size: 12px; margin: 0; }
    .tree-item { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; margin-bottom: 6px; font-size: 13px; }
    .error { color: #b3261e; font-size: 13px; }
    .m-card { border: 1px solid var(--border); border-radius: 10px; padding: 14px; background: #fff; display: flex; flex-direction: column; gap: 8px; flex: 1; min-width: 180px; }
    .m-card.raised { box-shadow: 0 2px 6px rgba(0,0,0,0.08); border-color: #d2e3fc; }
    .m-col { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
    .m-row { display: flex; flex-wrap: wrap; gap: 10px; align-items: stretch; }
    .m-row.spaceBetween { justify-content: space-between; }
    .m-row.center { align-items: center; }
    .m-divider { border: none; border-top: 1px solid var(--border); margin: 4px 0; }
    .m-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
    .m-table th, .m-table td { border: 1px solid var(--border); padding: 6px 8px; text-align: left; }
    .m-table th { background: #f1f3f4; font-weight: 600; }
    .m-progress { width: 100%; height: 8px; background: #e0e0e0; border-radius: 99px; overflow: hidden; }
    .m-progress-fill { height: 100%; background: var(--accent); }
    .m-slider-wrap { display: flex; align-items: center; gap: 10px; }
    .m-slider-wrap input[type=range] { flex: 1; }
    .m-chart { display: flex; align-items: flex-end; gap: 6px; height: 120px; padding: 8px; background: #f8f9fa; border: 1px solid var(--border); border-radius: 8px; }
    .m-bar-col { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 4px; height: 100%; justify-content: flex-end; font-size: 10px; color: var(--muted); }
    .m-bar { width: 100%; border-radius: 4px 4px 0 0; background: var(--accent); min-height: 2px; }
    .m-bar.processing { background: #9aa0a6; }
    .m-img-box { border: 1px dashed var(--border); border-radius: 8px; padding: 10px; background: #f8f9fa; font-size: 12px; color: var(--muted); }
    .log-box { background: #f1f3f4; border-radius: 8px; padding: 8px 10px; font-family: ui-monospace, monospace; font-size: 11px; max-height: 180px; overflow: auto; white-space: pre-wrap; }
    details.m-exp { border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; }
    details.m-exp summary { cursor: pointer; font-weight: 600; font-size: 13px; }
    @media (max-width: 900px) { main { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <header>
    <strong id="appTitle">Campaign Studio · A2UI v1.0 Preview &amp; Wire Inspector</strong>
    <span id="statusBadge">Loading status…</span>
  </header>
  <div class="notice">
    Local preview tool: lowers 1-node A2UI v1.0 macros via <code>MacroExpander</code>, supports Express DSL &amp; live two-way <code>@path</code> data bindings, and renders a lightweight DOM-safe preview of the composite catalog primitives (not Gemini Enterprise's native Angular Material renderer).
  </div>
  <main>
    <section class="panel">
      <div>
        <label for="macroSelect">Macro</label>
        <select id="macroSelect"><option value="">Auto-route from prompt</option></select>
      </div>
      <div>
        <label for="promptInput">Prompt</label>
        <textarea id="promptInput" rows="3">Deep-dive the LEGO Icons Dragon Ball Shenron Set trend</textarea>
      </div>
      <div class="chips" id="presetBar"></div>
      <label><input type="checkbox" id="liveToggle"> Use live Gemini Express DSL (requires GEMINI_API_KEY)</label>
      <label><input type="checkbox" id="replaceToggle"> Replace surface (deleteSurface + new surfaceId)</label>
      <button class="primary" id="runBtn" type="button">Expand &amp; Validate Macro</button>
      <div id="replyBox"></div>
      <div id="errorBox" class="error"></div>
      <div>
        <label>Live Data Model (sendDataModel: true)</label>
        <div id="dataModelBox" class="log-box">{}</div>
      </div>
      <div>
        <label>Emitted v1.0 Action Log</label>
        <div id="actionLogBox" class="log-box">Interact with controls to inspect outbound action envelopes.</div>
      </div>
    </section>
    <section class="panel">
      <div class="stats" id="statsBar"></div>
      <div class="tabs">
        <button class="secondary active" id="tabPreview" type="button">Visual Preview</button>
        <button class="secondary" id="tabSummary" type="button">Component List</button>
        <button class="secondary" id="tabExpress" type="button">Express DSL</button>
        <button class="secondary" id="tabMacro" type="button">1-Node Macro JSON</button>
        <button class="secondary" id="tabExpanded" type="button">Expanded v1.0 Wire JSON</button>
      </div>
      <div id="viewContainer"></div>
    </section>
  </main>
  <script>
    (function () {
      const state = {
        sessionId: "session-" + Math.random().toString(36).slice(2, 10),
        surfaceId: null,
        lastData: null,
        dataModel: {},
        componentsById: {},
        boundUpdaters: [],
        actionLog: [],
        tab: "preview"
      };
      const macroSelect = document.getElementById("macroSelect");
      const promptInput = document.getElementById("promptInput");
      const liveToggle = document.getElementById("liveToggle");
      const replaceToggle = document.getElementById("replaceToggle");
      const runBtn = document.getElementById("runBtn");
      const statusBadge = document.getElementById("statusBadge");
      const replyBox = document.getElementById("replyBox");
      const errorBox = document.getElementById("errorBox");
      const statsBar = document.getElementById("statsBar");
      const viewContainer = document.getElementById("viewContainer");
      const presetBar = document.getElementById("presetBar");
      const dataModelBox = document.getElementById("dataModelBox");
      const actionLogBox = document.getElementById("actionLogBox");

      const tabButtons = {
        preview: document.getElementById("tabPreview"),
        summary: document.getElementById("tabSummary"),
        express: document.getElementById("tabExpress"),
        macro: document.getElementById("tabMacro"),
        expanded: document.getElementById("tabExpanded")
      };

      function safeHttpUrl(raw) {
        try {
          const parsed = new URL(String(raw || ""));
          return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.toString() : null;
        } catch (_err) {
          return null;
        }
      }

      function clearNode(el) {
        while (el.firstChild) el.removeChild(el.firstChild);
      }

      const FORBIDDEN_KEYS = { "__proto__": true, "constructor": true, "prototype": true };

      function decodePointerTokens(path) {
        if (!path || path === "/") return [];
        const trimmed = path.startsWith("/") ? path.slice(1) : path;
        return trimmed.split("/").map(seg => seg.replace(/~1/g, "/").replace(/~0/g, "~"));
      }

      function getPath(path) {
        const tokens = decodePointerTokens(path);
        if (!tokens.length) return state.dataModel;
        let cur = state.dataModel;
        for (let i = 0; i < tokens.length; i++) {
          const tok = tokens[i];
          if (FORBIDDEN_KEYS[tok] || !cur || typeof cur !== "object") return undefined;
          if (!Object.prototype.hasOwnProperty.call(cur, tok)) return undefined;
          cur = cur[tok];
        }
        return cur;
      }

      function setPath(path, val) {
        const tokens = decodePointerTokens(path);
        if (!tokens.length) {
          if (val === null || val === undefined) {
            state.dataModel = {};
          } else if (typeof val === "object" && !Array.isArray(val)) {
            state.dataModel = JSON.parse(JSON.stringify(val));
          }
          dataModelBox.textContent = JSON.stringify(state.dataModel, null, 2);
          return;
        }
        for (let i = 0; i < tokens.length; i++) {
          if (FORBIDDEN_KEYS[tokens[i]]) return;
        }
        if (val === null || val === undefined) {
          let cur = state.dataModel;
          for (let i = 0; i < tokens.length - 1; i++) {
            const tok = tokens[i];
            if (!cur || typeof cur !== "object" || !Object.prototype.hasOwnProperty.call(cur, tok)) {
              dataModelBox.textContent = JSON.stringify(state.dataModel, null, 2);
              return;
            }
            cur = cur[tok];
          }
          if (cur && typeof cur === "object") {
            delete cur[tokens[tokens.length - 1]];
          }
        } else {
          let cur = state.dataModel;
          for (let i = 0; i < tokens.length - 1; i++) {
            const tok = tokens[i];
            if (!cur[tok] || typeof cur[tok] !== "object" || Array.isArray(cur[tok])) {
              cur[tok] = {};
            }
            cur = cur[tok];
          }
          cur[tokens[tokens.length - 1]] = val;
        }
        dataModelBox.textContent = JSON.stringify(state.dataModel, null, 2);
      }

      function updateBoundNodes() {
        state.boundUpdaters.forEach(fn => fn());
      }

      function resolveDynamic(val) {
        if (val && typeof val === "object" && !Array.isArray(val)) {
          if (typeof val["@path"] === "string") {
            return getPath(val["@path"]);
          }
          if (val["@call"] === "formatString" && val.args && typeof val.args.value === "string") {
            return val.args.value.replace(/\$\{([^}]+)\}/g, (_m, expr) => {
              const resolved = getPath(expr.trim());
              return resolved === undefined || resolved === null ? "" : String(resolved);
            });
          }
        }
        return val;
      }

      function emitAction(sourceId, actionObj) {
        if (!actionObj) return;
        if (actionObj.functionCall && actionObj.functionCall["@call"] === "openUrl") {
          const rawUrl = actionObj.functionCall.args ? resolveDynamic(actionObj.functionCall.args.url) : "";
          const safe = safeHttpUrl(rawUrl);
          if (safe) {
            window.open(safe, "_blank", "noopener,noreferrer");
          }
          state.actionLog.unshift({
            clientFunctionCall: {
              "@call": "openUrl",
              sourceComponentId: sourceId,
              url: safe || "(blocked invalid URL)"
            }
          });
          state.actionLog = state.actionLog.slice(0, 5);
          actionLogBox.textContent = JSON.stringify(state.actionLog, null, 2);
          return;
        }
        if (!actionObj.event) return;
        const resolvedCtx = {};
        const rawCtx = actionObj.event.context || {};
        Object.keys(rawCtx).forEach(k => {
          resolvedCtx[k] = resolveDynamic(rawCtx[k]);
        });
        const actionPayload = {
          name: actionObj.event.name,
          surfaceId: state.surfaceId,
          sourceComponentId: sourceId,
          context: resolvedCtx
        };
        if (actionObj.event.userMessage !== undefined && actionObj.event.userMessage !== null) {
          actionPayload.userMessage = String(resolveDynamic(actionObj.event.userMessage) ?? "");
        }
        const envelope = {
          version: "1.0",
          action: actionPayload
        };
        state.actionLog.unshift(envelope);
        state.actionLog = state.actionLog.slice(0, 5);
        actionLogBox.textContent = JSON.stringify(state.actionLog, null, 2);
      }

      function renderComponent(compId, byId, depth) {
        const comp = byId[compId];
        if (!comp || depth > 25) return document.createTextNode("");
        const type = comp.component;

        if (type === "MaterialText") {
          const hint = comp.usageHint || "body1";
          const tag = hint === "h1" ? "h1" : hint === "h2" ? "h2" : hint === "h3" ? "h3" : hint === "h4" ? "h4" : "div";
          const el = document.createElement(tag);
          el.style.margin = "0";
          if (hint === "caption" || hint === "subtitle2") {
            el.style.fontSize = "12px";
            el.style.color = "#5f6368";
          } else if (hint === "subtitle1") {
            el.style.fontWeight = "600";
            el.style.fontSize = "14px";
          } else if (hint === "body2") {
            el.style.fontSize = "13px";
          }
          const syncText = () => {
            el.textContent = String(resolveDynamic(comp.text) ?? "");
          };
          syncText();
          if (comp.text && typeof comp.text === "object") {
            state.boundUpdaters.push(syncText);
          }
          return el;
        }
        if (type === "MaterialDivider") {
          const hr = document.createElement("hr");
          hr.className = "m-divider";
          return hr;
        }
        if (type === "MaterialColumn") {
          const el = document.createElement("div");
          el.className = "m-col";
          (comp.children || []).forEach(cid => el.appendChild(renderComponent(cid, byId, depth + 1)));
          return el;
        }
        if (type === "MaterialRow") {
          const el = document.createElement("div");
          el.className = "m-row" + (comp.justify === "spaceBetween" ? " spaceBetween" : "") + (comp.align === "center" ? " center" : "");
          (comp.children || []).forEach(cid => el.appendChild(renderComponent(cid, byId, depth + 1)));
          return el;
        }
        if (type === "MaterialCard") {
          const el = document.createElement("div");
          el.className = "m-card" + (comp.appearance === "raised" ? " raised" : "");
          (comp.children || []).forEach(cid => el.appendChild(renderComponent(cid, byId, depth + 1)));
          return el;
        }
        if (type === "MaterialButton") {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = comp.variant === "raised" ? "primary" : "secondary";
          btn.textContent = String(resolveDynamic(comp.label) || "Action");
          btn.addEventListener("click", () => emitAction(comp.id, comp.action));
          return btn;
        }
        if (type === "MaterialProgressBar") {
          const wrap = document.createElement("div");
          wrap.className = "m-progress";
          const fill = document.createElement("div");
          fill.className = "m-progress-fill";
          const syncProgress = () => {
            const rawPct = resolveDynamic(comp.value);
            const pct = Math.max(0, Math.min(100, Number(rawPct ?? 0)));
            fill.style.width = pct + "%";
            wrap.title = pct + "%";
          };
          syncProgress();
          if (comp.value && typeof comp.value === "object") {
            state.boundUpdaters.push(syncProgress);
          }
          wrap.appendChild(fill);
          return wrap;
        }
        if (type === "MaterialSlider") {
          const wrap = document.createElement("div");
          wrap.className = "m-slider-wrap";
          const input = document.createElement("input");
          input.type = "range";
          input.min = String(resolveDynamic(comp.min) ?? 0);
          input.max = String(resolveDynamic(comp.max) ?? 100);
          input.step = String(resolveDynamic(comp.step) ?? 1);
          const boundPath = comp.value && typeof comp.value === "object" ? comp.value["@path"] : null;
          const rawVal = resolveDynamic(comp.value);
          const currentVal =
            rawVal !== undefined && rawVal !== null && rawVal !== ""
              ? Number(rawVal)
              : Number(input.min);
          input.value = String(currentVal);
          const readout = document.createElement("span");
          readout.style.fontSize = "12px";
          readout.textContent = String(currentVal);
          if (boundPath) {
            state.boundUpdaters.push(() => {
              const nextRaw = getPath(boundPath);
              if (nextRaw === undefined || nextRaw === null || nextRaw === "") return;
              const nextNum = Number(nextRaw);
              if (document.activeElement !== input && input.value !== String(nextNum)) {
                input.value = String(nextNum);
              }
              readout.textContent = String(nextNum);
            });
          }
          input.addEventListener("input", () => {
            const num = Number(input.value);
            readout.textContent = String(num);
            if (boundPath) {
              setPath(boundPath, num);
              updateBoundNodes();
            }
          });
          wrap.appendChild(input);
          wrap.appendChild(readout);
          return wrap;
        }
        if (type === "MaterialChips") {
          const wrap = document.createElement("div");
          wrap.className = "chips";
          const boundPath = comp.value && typeof comp.value === "object" ? comp.value["@path"] : null;
          const selected = String(resolveDynamic(comp.value) ?? "");
          (comp.options || []).forEach(opt => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "secondary" + (selected === opt.value ? " active" : "");
            btn.textContent = String(resolveDynamic(opt.label) ?? opt.value);
            btn.addEventListener("click", () => {
              if (boundPath) setPath(boundPath, opt.value);
              emitAction(comp.id, comp.action);
              renderView();
            });
            wrap.appendChild(btn);
          });
          return wrap;
        }
        if (type === "MaterialTabs") {
          const wrap = document.createElement("div");
          wrap.className = "m-col";
          const bar = document.createElement("div");
          bar.className = "tabs";
          const boundPath = comp.activeTab && typeof comp.activeTab === "object" ? comp.activeTab["@path"] : null;
          const tabs = comp.tabs || [];
          const rawTab = resolveDynamic(comp.activeTab);
          const activeIdx = tabs.length
            ? Math.max(0, Math.min(tabs.length - 1, Number(rawTab ?? 0)))
            : 0;
          tabs.forEach((tab, idx) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "secondary" + (idx === activeIdx ? " active" : "");
            btn.textContent = String(resolveDynamic(tab.label) || ("Tab " + (idx + 1)));
            btn.addEventListener("click", () => {
              if (boundPath) {
                setPath(boundPath, idx);
                renderView();
              }
            });
            bar.appendChild(btn);
          });
          wrap.appendChild(bar);
          if (tabs[activeIdx] && tabs[activeIdx].content) {
            wrap.appendChild(renderComponent(tabs[activeIdx].content, byId, depth + 1));
          }
          return wrap;
        }
        if (type === "MaterialTable") {
          const table = document.createElement("table");
          table.className = "m-table";
          const cols = comp.columns || [];
          const thead = document.createElement("thead");
          const htr = document.createElement("tr");
          cols.forEach(col => {
            const th = document.createElement("th");
            th.textContent = col.header;
            htr.appendChild(th);
          });
          thead.appendChild(htr);
          table.appendChild(thead);
          const tbody = document.createElement("tbody");
          (comp.rows || []).forEach(row => {
            const tr = document.createElement("tr");
            cols.forEach(col => {
              const td = document.createElement("td");
              const cellVal = String(row[col.field] ?? "");
              const safe = col.field === "url" ? safeHttpUrl(cellVal) : null;
              if (safe) {
                const a = document.createElement("a");
                a.href = safe;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
                a.textContent = safe;
                td.appendChild(a);
              } else {
                td.textContent = cellVal;
              }
              tr.appendChild(td);
            });
            tbody.appendChild(tr);
          });
          table.appendChild(tbody);
          return table;
        }
        if (type === "MaterialExpansionPanel") {
          const det = document.createElement("details");
          det.className = "m-exp";
          if (resolveDynamic(comp.expanded)) det.open = true;
          const sum = document.createElement("summary");
          sum.textContent = String(resolveDynamic(comp.title) || "Details");
          det.appendChild(sum);
          const body = document.createElement("div");
          body.className = "m-col";
          body.style.marginTop = "8px";
          (comp.children || []).forEach(cid => body.appendChild(renderComponent(cid, byId, depth + 1)));
          det.appendChild(body);
          return det;
        }
        if (type === "MaterialImage") {
          const box = document.createElement("div");
          box.className = "m-img-box";
          const safe = safeHttpUrl(resolveDynamic(comp.url));
          const altText = String(resolveDynamic(comp.alt) || "");
          if (safe) {
            const img = document.createElement("img");
            img.src = safe;
            img.alt = altText;
            img.style.maxWidth = "100%";
            img.style.maxHeight = "220px";
            img.style.borderRadius = "6px";
            img.style.display = "block";
            img.style.marginBottom = "6px";
            img.addEventListener("error", () => { img.style.display = "none"; });
            box.appendChild(img);
          }
          const label = document.createElement("div");
          label.textContent = altText || "Image preview";
          box.appendChild(label);
          if (safe) {
            const link = document.createElement("a");
            link.href = safe;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.textContent = safe;
            box.appendChild(link);
          }
          return box;
        }
        if (type === "VegaChart") {
          const vals = (comp.spec && comp.spec.data && comp.spec.data.values) || [];
          const outer = document.createElement("div");
          outer.className = "m-col";
          const chart = document.createElement("div");
          chart.className = "m-chart";
          vals.forEach(pt => {
            const col = document.createElement("div");
            col.className = "m-bar-col";
            const bar = document.createElement("div");
            bar.className = "m-bar" + (pt.window === "Processing" ? " processing" : "");
            bar.style.height = Math.max(4, Math.min(100, Number(pt.score || 0))) + "%";
            bar.title = pt.day + ": " + pt.score + " (" + pt.window + ")";
            const lbl = document.createElement("span");
            lbl.textContent = String(pt.day || "");
            col.appendChild(bar);
            col.appendChild(lbl);
            chart.appendChild(col);
          });
          outer.appendChild(chart);
          const note = document.createElement("div");
          note.style.fontSize = "11px";
          note.style.color = "#5f6368";
          note.textContent = "Approximate bar preview (full Vega-Lite spec in Expanded Wire JSON)";
          outer.appendChild(note);
          return outer;
        }
        const fallback = document.createElement("div");
        fallback.className = "tree-item";
        fallback.textContent = type + " (" + comp.id + ")";
        return fallback;
      }

      function renderView() {
        Object.keys(tabButtons).forEach(k => {
          tabButtons[k].className = "secondary" + (state.tab === k ? " active" : "");
        });
        clearNode(viewContainer);
        if (!state.lastData) return;
        if (state.tab === "express") {
          const pre = document.createElement("pre");
          pre.textContent = state.lastData.express_dsl || "(not available)";
          viewContainer.appendChild(pre);
          return;
        }
        if (state.tab === "macro") {
          const pre = document.createElement("pre");
          pre.textContent = JSON.stringify(state.lastData.macro_messages, null, 2);
          viewContainer.appendChild(pre);
          return;
        }
        if (state.tab === "expanded") {
          const pre = document.createElement("pre");
          pre.textContent = JSON.stringify(state.lastData.expanded_messages, null, 2);
          viewContainer.appendChild(pre);
          return;
        }
        const turnComps = [];
        (state.lastData.expanded_messages || []).forEach(m => {
          ["createSurface", "updateComponents"].forEach(k => {
            if (m[k] && Array.isArray(m[k].components)) {
              m[k].components.forEach(c => {
                turnComps.push(c);
              });
            }
          });
        });
        if (state.tab === "preview") {
          state.boundUpdaters = [];
          if (state.componentsById.root) {
            viewContainer.appendChild(renderComponent("root", state.componentsById, 0));
          } else {
            const p = document.createElement("div");
            p.textContent = "No root component in this turn.";
            viewContainer.appendChild(p);
          }
          return;
        }
        const comps = turnComps.length ? turnComps : Object.values(state.componentsById);
        comps.forEach(comp => {
          const card = document.createElement("div");
          card.className = "tree-item";
          const title = document.createElement("strong");
          title.textContent = comp.component + " (" + comp.id + ")";
          card.appendChild(title);
          if (typeof comp.text === "string") {
            const p = document.createElement("div");
            p.textContent = comp.text;
            card.appendChild(p);
          }
          if (typeof comp.url === "string") {
            const safe = safeHttpUrl(comp.url);
            if (safe) {
              const link = document.createElement("a");
              link.href = safe;
              link.target = "_blank";
              link.rel = "noopener noreferrer";
              link.textContent = safe;
              card.appendChild(link);
            }
          }
          viewContainer.appendChild(card);
        });
      }

      async function fetchWithTimeout(url, options, timeoutMs) {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), timeoutMs);
        try {
          return await fetch(url, Object.assign({}, options, { signal: controller.signal }));
        } finally {
          clearTimeout(timer);
        }
      }

      async function runTurn() {
        errorBox.textContent = "";
        runBtn.disabled = true;
        if (liveToggle.checked) {
          replyBox.textContent = "Generating via live Gemini Express DSL…";
        }
        try {
          const resp = await fetchWithTimeout("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              session_id: state.sessionId,
              surface_id: state.surfaceId,
              replace_surface: replaceToggle.checked,
              prompt: promptInput.value,
              macro_override: macroSelect.value,
              use_live_gemini: liveToggle.checked
            })
          }, 30000);
          const data = await resp.json();
          if (!resp.ok) {
            errorBox.textContent = data.error || ("HTTP " + resp.status);
            return;
          }
          state.lastData = data;
          state.surfaceId = data.surface_id;
          (data.expanded_messages || []).forEach(m => {
            if (m.deleteSurface) {
              state.dataModel = {};
              state.componentsById = {};
            }
            if (m.createSurface) {
              state.componentsById = {};
              state.dataModel =
                m.createSurface.dataModel &&
                typeof m.createSurface.dataModel === "object" &&
                !Array.isArray(m.createSurface.dataModel)
                  ? JSON.parse(JSON.stringify(m.createSurface.dataModel))
                  : {};
              if (Array.isArray(m.createSurface.components)) {
                m.createSurface.components.forEach(c => {
                  state.componentsById[c.id] = c;
                });
              }
            }
            if (m.updateComponents && Array.isArray(m.updateComponents.components)) {
              m.updateComponents.components.forEach(c => {
                state.componentsById[c.id] = c;
              });
            }
            if (m.updateDataModel) {
              const dmPath =
                typeof m.updateDataModel.path === "string"
                  ? m.updateDataModel.path
                  : "/";
              setPath(dmPath, m.updateDataModel.value);
            }
          });
          dataModelBox.textContent = JSON.stringify(state.dataModel, null, 2);
          replyBox.textContent = data.reply || "";
          statsBar.textContent =
            "Macro: " + data.macro_name +
            " · Surface: " + data.surface_id +
            " · Mode: " + data.backend_mode +
            " · Compression: " + data.input_component_count + " -> " +
            data.expanded_component_count + " (" + data.compression_ratio + "x)";
          renderView();
        } catch (err) {
          errorBox.textContent = String(err);
        } finally {
          runBtn.disabled = false;
        }
      }

      Object.keys(tabButtons).forEach(k => {
        tabButtons[k].addEventListener("click", () => { state.tab = k; renderView(); });
      });
      runBtn.addEventListener("click", runTurn);

      const presets = [
        ["Trend Deep-Dive", "TrendExplanationCanvas", "Deep-dive the LEGO Icons Dragon Ball Shenron Set trend"],
        ["Asset Studio", "AssetStudioCanvas", "Build a Demand Gen asset studio with compliance review"],
        ["6-Tab Studio", "CampaignStudioShell", "Open the 6-tab Campaign Studio workspace"],
        ["MMM Optimizer", "CampaignOptimizationPanel", "Optimize Q4 channel budget with MMM ROAS projections"]
      ];
      presets.forEach(([label, macro, prompt]) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "secondary";
        btn.textContent = label;
        btn.addEventListener("click", () => {
          macroSelect.value = macro;
          promptInput.value = prompt;
          runTurn();
        });
        presetBar.appendChild(btn);
      });

      fetchWithTimeout("/api/status", {}, 10000)
        .then(r => r.json())
        .then(info => {
          statusBadge.textContent = "A2UI v" + info.protocol_version + " · Express DSL · " + info.sub_agents.length + " ADK sub-agents · " + (info.gemini_api_key_configured ? "GEMINI_API_KEY set" : "Offline deterministic mode");
          (info.macros || []).forEach(name => {
            const opt = document.createElement("option");
            opt.value = name;
            opt.textContent = name;
            macroSelect.appendChild(opt);
          });
          return runTurn();
        })
        .catch(err => { errorBox.textContent = String(err); });
    })();
  </script>
</body>
</html>
"""


def create_handler_class(
    *,
    tracker: Optional[SurfaceSessionTracker] = None,
    client_factory: Optional[Callable[[], Any]] = None,
) -> type[http.server.BaseHTTPRequestHandler]:
    """Creates a same-origin HTTP handler for the local macro preview & inspector."""
    session_tracker = tracker or SurfaceSessionTracker()
    orchestrator = deploy_agent.create_marketing_orchestrator()
    sub_agent_names = [sub.name for sub in orchestrator.sub_agents]

    class InspectorHandler(http.server.BaseHTTPRequestHandler):
        """Serves the DOM-safe A2UI v1.0 Visual Preview & Wire Inspector."""

        def _send_bytes(self, status: int, content_type: str, data: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, status: int, body: Mapping[str, Any]) -> None:
            encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, "application/json; charset=utf-8", encoded)

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/":
                self._send_bytes(
                    200, "text/html; charset=utf-8", INSPECTOR_HTML.encode("utf-8")
                )
                return
            if path == "/api/status":
                self._send_json(
                    200,
                    {
                        "protocol_version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                        "inference_format": "express",
                        "catalog_id": a2ui_macros.COMPOSITE_CATALOG_ID,
                        "orchestrator": orchestrator.name,
                        "sub_agents": sub_agent_names,
                        "macros": sorted(a2ui_macros.MACRO_NAMES),
                        "gemini_api_key_configured": bool(
                            os.environ.get("GEMINI_API_KEY", "").strip()
                        ),
                        "remote_stream_assist_enabled": False,
                        "renderer_mode": "lightweight_local_preview",
                    },
                )
                return
            self._send_json(404, {"error": f"Unknown route: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path not in ("/api/chat", "/api/asset_studio"):
                self._send_json(404, {"error": f"Unknown route: {path}"})
                return

            raw_length = self.headers.get("Content-Length", "0")
            try:
                content_length = int(raw_length)
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length header."})
                return
            if content_length < 0:
                self._send_json(400, {"error": "Negative Content-Length header."})
                return
            if content_length > MAX_BODY_BYTES:
                self.close_connection = True
                self._send_json(
                    413,
                    {"error": f"Request body exceeds {MAX_BODY_BYTES} byte limit."},
                )
                return

            raw_body = self.rfile.read(content_length) if content_length else b"{}"
            try:
                req = json.loads(raw_body.decode("utf-8"))
            except ValueError as err:
                self._send_json(400, {"error": f"Invalid JSON body: {err}"})
                return
            if not isinstance(req, dict):
                self._send_json(400, {"error": "Request body must be a JSON object."})
                return

            if req.get("use_remote_stream_assist"):
                self._send_json(
                    403,
                    {
                        "error": (
                            "Remote streamAssist calls are disabled in the local"
                            " preview server."
                        )
                    },
                )
                return

            prompt = str(req.get("prompt", "")).strip()
            if not prompt:
                self._send_json(400, {"error": "Field 'prompt' is required."})
                return

            session_id = str(req.get("session_id", "default")).strip() or "default"
            req_surface_id = req.get("surface_id")
            if req_surface_id is not None:
                req_surface_id = str(req_surface_id).strip() or None
            replace_surface = bool(req.get("replace_surface", False))
            macro_override = (
                "AssetStudioCanvas"
                if path == "/api/asset_studio"
                else str(req.get("macro_override", "")).strip()
            )
            use_live_gemini = bool(req.get("use_live_gemini", False))
            target_macro = route_macro_for_prompt(prompt, override=macro_override)

            if use_live_gemini:
                raw_model = req.get("model")
                requested_model = (
                    str(raw_model).strip() if raw_model is not None else ""
                ) or deploy_agent.DEFAULT_GEMINI_MODEL
                chosen_surface_id, prelude = session_tracker.begin_live_turn(
                    session_id, req_surface_id
                )
                try:
                    live_out, model_used = asyncio.run(
                        deploy_agent.generate_macro_with_gemini(
                            prompt,
                            target_macro,
                            surface_id=chosen_surface_id,
                            model=requested_model,
                            client_factory=client_factory,
                        )
                    )
                    macro_messages = [*prelude, *live_out["macro_messages"]]
                    validated = session_tracker.apply_raw_macro_messages(
                        session_id, macro_messages
                    )
                    express_dsl = live_out["express_dsl"]
                    reply = live_out["reply"] or (
                        f"Generated {target_macro} via Express DSL ({model_used})."
                    )
                    backend_mode = "gemini_live_express"
                except Exception as err:
                    self._send_json(502, {"error": f"Live Gemini call failed: {err}"})
                    return
            else:
                backend_mode = "deterministic_local"
                model_used = "local-preset"
                reply = f"Expanded and validated {target_macro} deterministically."
                macro_component, initial_data = build_preset_macro_turn(
                    target_macro, prompt
                )
                try:
                    chosen_surface_id, macro_messages, validated = (
                        session_tracker.apply_component_turn(
                            session_id,
                            macro_component,
                            initial_data=initial_data,
                            surface_id=req_surface_id,
                            replace_surface=replace_surface,
                        )
                    )
                    express_dsl = deploy_agent.decompile_to_express(
                        macro_messages, surface_id=chosen_surface_id, use_macros=True
                    )
                except Exception as err:
                    self._send_json(
                        422, {"error": f"A2UI v1.0 validation failed: {err}"}
                    )
                    return

            def _msg_comp_count(msgs: Sequence[Mapping[str, Any]]) -> int:
                return sum(
                    len(m[k]["components"])
                    for m in msgs
                    for k in ("createSurface", "updateComponents")
                    if isinstance(m.get(k), Mapping)
                    and isinstance(m[k].get("components"), list)
                )

            input_count = _msg_comp_count(macro_messages)
            expanded_count = _msg_comp_count(validated)
            self._send_json(
                200,
                {
                    "reply": reply,
                    "backend_mode": backend_mode,
                    "model_used": model_used,
                    "macro_name": target_macro,
                    "surface_id": chosen_surface_id,
                    "input_component_count": max(input_count, 1),
                    "expanded_component_count": expanded_count,
                    "compression_ratio": round(expanded_count / max(input_count, 1), 2),
                    "express_dsl": express_dsl,
                    "macro_messages": macro_messages,
                    "expanded_messages": validated,
                },
            )

    return InspectorHandler


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        description="Run the local A2UI v1.0 Preview & Wire Inspector server."
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help="Interface to bind (defaults to 127.0.0.1 for local-only safety).",
    )
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="TCP port to listen on."
    )
    args = parser.parse_args(argv)

    handler_cls = create_handler_class()
    server = http.server.ThreadingHTTPServer((args.host, args.port), handler_cls)
    print(f"Serving A2UI v1.0 Preview & Inspector on http://{args.host}:{args.port}")
    with server:
        server.serve_forever()


if __name__ == "__main__":
    main()
