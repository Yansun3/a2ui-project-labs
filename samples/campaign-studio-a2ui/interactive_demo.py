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

"""Lightweight local A2UI v1.0 Macro Expansion & Wire Inspector server.

Important: The embedded UI is a **DOM-safe macro inspector and structured preview**
(using `textContent`, `addEventListener`, and strict `http:`/`https:` URL checks),
NOT a native A2UI renderer. It lets developers author or generate 1-node macros,
lower them via `a2ui.transformers.macros.MacroExpander`, strictly validate them with
`PayloadValidator(..., STRICT_VALIDATION)`, and inspect the exact before/after wire
messages and compression ratio.

Security defaults:
- Binds `127.0.0.1` by default (pass `--host` to opt in to other interfaces).
- Same-origin only (no `Access-Control-Allow-Origin: *`).
- Caps POST request bodies at 1 MiB (`MAX_BODY_BYTES`).
- Defaults `use_live_gemini` to `False` (no paid API calls unless opted in).
- Disables remote Discovery Engine `streamAssist` unless started with
  `--enable-remote-stream-assist`.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Mapping, Sequence
import http.server
import json
import os
import threading
from typing import Any, Optional

import a2ui_macros
import deploy_agent

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8895
MAX_BODY_BYTES = 1_048_576  # 1 MiB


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
            "12-point",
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


def build_preset_macro_component(macro_name: str, prompt: str = "") -> dict[str, Any]:
    """Returns a deterministic, schema-valid 1-node macro component for offline inspection."""
    topic = prompt.strip()[:80] or "LEGO Icons Dragon Ball Shenron Set"

    if macro_name == "AssetStudioCanvas":
        return {
            "id": "root",
            "component": "AssetStudioCanvas",
            "campaign_name": f"Demand Gen · Creative Asset Studio ({topic})",
            "ad_format": "Demand Gen (single image)",
            "brand_guideline": "Brand Guidelines",
            "language": "English (US)",
            "headline": "Build Stories That Stand Out",
            "description": (
                "Reach high-intent audiences with multi-ratio Demand Gen variants "
                "audited against brand, legal, and safe-zone guidelines."
            ),
            "compliance_summary": "1 Critical · 1 Suggestion · 1 Aligned",
            "version_number": 1,
        }
    if macro_name == "CampaignStudioShell":
        return {
            "id": "root",
            "component": "CampaignStudioShell",
            "campaign_title": f"Q4 Launch · {topic}",
            "plan_status": "In Review",
            "total_budget_k": 500,
        }
    if macro_name == "CampaignOptimizationPanel":
        return {
            "id": "root",
            "component": "CampaignOptimizationPanel",
            "heading": f"MMM Budget Allocation · {topic}",
            "total_budget_k": 500,
        }
    if macro_name == "TopTrendsBoard":
        return {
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
        }
    if macro_name == "PersonaInsightsCard":
        return {
            "id": "root",
            "component": "PersonaInsightsCard",
            "persona_name": "Collector-Tier Enthusiasts (18-44)",
            "audience_share": "58% of target reach",
            "channels": "YouTube, Shorts, Specialty Communities",
            "motivation": "Limited-edition craftsmanship and nostalgia.",
            "creative_hook": "Display-grade detail built for lifelong fans.",
        }
    if macro_name == "CreativeBriefCard":
        return {
            "id": "root",
            "component": "CreativeBriefCard",
            "brief_title": f"Master Campaign Brief · {topic}",
            "objective": "Drive launch-week awareness and qualified site visits.",
            "core_message": "Turn cultural momentum into high-intent conversion.",
            "kpis": "4.2x ROAS, +18% branded search lift, <1.8% bounce delta",
            "deliverables": "4 aspect-ratio stills, 2 Shorts cutdowns, compliance log",
        }
    if macro_name == "CampaignOverviewBoard":
        return {
            "id": "root",
            "component": "CampaignOverviewBoard",
            "campaign_title": f"Overview · {topic}",
            "plan_status": "Ready for Review",
            "total_budget_label": "$500K",
            "projected_roas_label": "4.2x",
        }
    if macro_name == "AssetApprovalCard":
        return {
            "id": "root",
            "component": "AssetApprovalCard",
            "asset_title": "Landscape Hero (1.91:1)",
            "ad_format": "Demand Gen (1200 x 628)",
            "compliance_status": "Aligned",
            "preview_url": "https://example.com/assets/hero-1200x628.png",
            "notes": "Cleared copy and safe-zone margin checks.",
        }
    if macro_name == "TrendInsightCard":
        return {
            "id": "root",
            "component": "TrendInsightCard",
            "trend_name": topic,
            "category": "Culture",
            "growth_badge": "+240%",
            "trend_id": "trend-spotlight",
        }
    return {
        "id": "root",
        "component": "TrendExplanationCanvas",
        "trend_name": topic,
        "growth_badge": "+240% search interest",
        "summary": (
            f"Deterministic sample analysis for '{topic}'. Enable live Gemini "
            "with GEMINI_API_KEY to synthesize real model output."
        ),
        "key_identifiers": "#BreakoutTrend, #CreatorWalkthrough, #FirstLook",
        "user_participation": "Creators share hands-on reviews and side-by-side demos.",
        "audience_profile": "Enthusiast communities and early adopters (18-44).",
        "timeline": "Early teasers 3 weeks ago; creator velocity peaking this week.",
        "top_videos": [{
            "title": f"{topic} — Hands-on First Look",
            "channel": "Sample Creator Studio",
            "views": "1.2M views",
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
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
    }


class SurfaceSessionTracker:
    """Tracks active `surfaceId`s so follow-up turns obey A2UI v1.0 uniqueness."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, set[str]] = {}
        self._counter = 0

    def wrap_component_messages(
        self,
        session_id: str,
        macro_component: Mapping[str, Any],
        *,
        surface_id: Optional[str] = None,
        replace_surface: bool = False,
    ) -> tuple[str, list[dict[str, Any]], set[str]]:
        """Builds v1.0 messages without re-emitting `createSurface` on an active ID."""
        with self._lock:
            active = self._sessions.setdefault(session_id, set())
            prior_snapshot = set(active)
            if surface_id and surface_id in active:
                if replace_surface:
                    self._counter += 1
                    new_id = f"surface-{self._counter}"
                    messages = [
                        {
                            "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                            "deleteSurface": {"surfaceId": surface_id},
                        },
                        {
                            "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                            "createSurface": {
                                "surfaceId": new_id,
                                "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
                            },
                        },
                        {
                            "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                            "updateComponents": {
                                "surfaceId": new_id,
                                "components": [dict(macro_component)],
                            },
                        },
                    ]
                    return new_id, messages, prior_snapshot
                messages = [{
                    "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                    "updateComponents": {
                        "surfaceId": surface_id,
                        "components": [dict(macro_component)],
                    },
                }]
                return surface_id, messages, prior_snapshot

            if surface_id:
                chosen_id = surface_id
            else:
                self._counter += 1
                chosen_id = f"surface-{self._counter}"
            messages = [
                {
                    "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                    "createSurface": {
                        "surfaceId": chosen_id,
                        "catalogId": a2ui_macros.COMPOSITE_CATALOG_ID,
                    },
                },
                {
                    "version": a2ui_macros.A2UI_PROTOCOL_VERSION,
                    "updateComponents": {
                        "surfaceId": chosen_id,
                        "components": [dict(macro_component)],
                    },
                },
            ]
            return chosen_id, messages, prior_snapshot

    def commit(self, session_id: str, messages: Sequence[Mapping[str, Any]]) -> None:
        with self._lock:
            active = self._sessions.setdefault(session_id, set())
            for msg in messages:
                if "createSurface" in msg:
                    active.add(msg["createSurface"]["surfaceId"])
                elif "deleteSurface" in msg:
                    active.discard(msg["deleteSurface"]["surfaceId"])


INSPECTOR_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Campaign Studio · A2UI v1.0 Macro &amp; Wire Inspector</title>
  <style>
    :root { --bg:#f8f9fa; --card:#fff; --ink:#1f1f1f; --muted:#5f6368; --border:#dadce0; --accent:#0b57d0; }
    * { box-sizing: border-box; }
    body { font-family: system-ui, -apple-system, Roboto, sans-serif; margin: 0; background: var(--bg); color: var(--ink); }
    header { background: var(--card); border-bottom: 1px solid var(--border); padding: 12px 20px; display: flex; justify-content: space-between; align-items: center; gap: 12px; }
    .notice { background: #e8f1ff; color: #0842a0; padding: 8px 20px; font-size: 13px; border-bottom: 1px solid #c2dbff; }
    main { display: grid; grid-template-columns: 360px 1fr; gap: 16px; padding: 16px 20px; max-width: 1440px; margin: 0 auto; }
    .panel { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; display: flex; flex-direction: column; gap: 12px; }
    label { font-size: 12px; font-weight: 600; color: var(--muted); display: block; margin-bottom: 4px; }
    textarea, select, button { font: inherit; }
    textarea, select { width: 100%; padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; }
    button.primary { background: var(--accent); color: #fff; border: none; border-radius: 8px; padding: 10px 14px; font-weight: 600; cursor: pointer; }
    button.secondary { background: #fff; color: var(--ink); border: 1px solid var(--border); border-radius: 8px; padding: 6px 10px; cursor: pointer; font-size: 12px; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .stats { display: flex; flex-wrap: wrap; gap: 12px; font-size: 13px; color: var(--muted); }
    .tabs { display: flex; gap: 8px; border-bottom: 1px solid var(--border); padding-bottom: 8px; }
    pre { background: #1e1e1e; color: #e8eaed; padding: 12px; border-radius: 8px; overflow: auto; max-height: 62vh; font-size: 12px; margin: 0; }
    .tree-item { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; margin-bottom: 6px; font-size: 13px; }
    .error { color: #b3261e; font-size: 13px; }
    @media (max-width: 900px) { main { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <header>
    <strong id="appTitle">Campaign Studio · A2UI v1.0 Macro &amp; Wire Inspector</strong>
    <span id="statusBadge">Loading status…</span>
  </header>
  <div class="notice">
    Local inspection tool: compiles 1-node A2UI v1.0 macros via official <code>MacroExpander</code> and validates output with <code>PayloadValidator (STRICT_VALIDATION)</code>. This UI is a DOM-safe structured preview and wire inspector, not a native A2UI renderer.
  </div>
  <main>
    <section class="panel">
      <div>
        <label for="macroSelect">Macro</label>
        <select id="macroSelect"><option value="">Auto-route from prompt</option></select>
      </div>
      <div>
        <label for="promptInput">Prompt</label>
        <textarea id="promptInput" rows="4">Deep-dive the LEGO Icons Dragon Ball Shenron Set trend</textarea>
      </div>
      <div class="chips" id="presetBar"></div>
      <label><input type="checkbox" id="liveToggle"> Use live Gemini API (opt-in; requires GEMINI_API_KEY)</label>
      <label><input type="checkbox" id="replaceToggle"> Replace surface (deleteSurface + new surfaceId)</label>
      <button class="primary" id="runBtn" type="button">Expand &amp; Validate Macro</button>
      <div id="replyBox"></div>
      <div id="errorBox" class="error"></div>
    </section>
    <section class="panel">
      <div class="stats" id="statsBar"></div>
      <div class="tabs">
        <button class="secondary" id="tabSummary" type="button">Component List</button>
        <button class="secondary" id="tabMacro" type="button">1-Node Macro JSON</button>
        <button class="secondary" id="tabExpanded" type="button">Expanded v1.0 Wire JSON</button>
      </div>
      <div id="viewContainer"></div>
    </section>
  </main>
  <script>
    (function () {
      const state = { sessionId: "session-" + Math.random().toString(36).slice(2, 10), surfaceId: null, lastData: null, tab: "summary" };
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

      function renderView() {
        clearNode(viewContainer);
        if (!state.lastData) return;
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
        const updateMsg = (state.lastData.expanded_messages || []).find(m => m.updateComponents);
        const comps = updateMsg ? updateMsg.updateComponents.components : [];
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

      document.getElementById("tabSummary").addEventListener("click", () => { state.tab = "summary"; renderView(); });
      document.getElementById("tabMacro").addEventListener("click", () => { state.tab = "macro"; renderView(); });
      document.getElementById("tabExpanded").addEventListener("click", () => { state.tab = "expanded"; renderView(); });
      runBtn.addEventListener("click", runTurn);

      const presets = [
        ["Trend Deep-Dive", "TrendExplanationCanvas", "Deep-dive the LEGO Icons Dragon Ball Shenron Set trend"],
        ["Asset Studio", "AssetStudioCanvas", "Build a Demand Gen asset studio with 12-point compliance review"],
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
          statusBadge.textContent = "A2UI v" + info.protocol_version + " · " + info.sub_agents.length + " ADK sub-agents · " + (info.gemini_api_key_configured ? "GEMINI_API_KEY set" : "Offline deterministic mode");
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
    enable_remote_stream_assist: bool = False,
    tracker: Optional[SurfaceSessionTracker] = None,
) -> type[http.server.BaseHTTPRequestHandler]:
    """Creates a same-origin HTTP handler backed by the ADK orchestrator & strict validator."""
    session_tracker = tracker or SurfaceSessionTracker()
    orchestrator = deploy_agent.create_marketing_orchestrator()
    sub_agent_names = [sub.name for sub in orchestrator.sub_agents]

    class InspectorHandler(http.server.BaseHTTPRequestHandler):
        """Serves the DOM-safe A2UI v1.0 Macro & Wire Inspector."""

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
                        "catalog_id": a2ui_macros.COMPOSITE_CATALOG_ID,
                        "orchestrator": orchestrator.name,
                        "sub_agents": sub_agent_names,
                        "macros": sorted(a2ui_macros.MACRO_NAMES),
                        "gemini_api_key_configured": bool(
                            os.environ.get("GEMINI_API_KEY", "").strip()
                        ),
                        "remote_stream_assist_enabled": enable_remote_stream_assist,
                        "renderer_mode": "inspector_preview_only",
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

            if req.get("use_remote_stream_assist") and not enable_remote_stream_assist:
                self._send_json(
                    403,
                    {
                        "error": (
                            "Remote streamAssist is disabled by default. Restart with "
                            "--enable-remote-stream-assist to opt in."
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

            backend_mode = "deterministic_local"
            model_used = "local-preset"
            reply = f"Expanded and validated {target_macro} deterministically."
            macro_component = build_preset_macro_component(target_macro, prompt)

            if use_live_gemini:
                try:
                    live_out, model_used = asyncio.run(
                        deploy_agent.generate_macro_with_gemini(
                            prompt,
                            target_macro,
                            model=str(
                                req.get("model", deploy_agent.DEFAULT_GEMINI_MODEL)
                            ),
                        )
                    )
                    macro_component = live_out["component"]
                    reply = str(live_out.get("reply", "")).strip() or (
                        f"Generated {target_macro} via {model_used}."
                    )
                    backend_mode = "gemini_live"
                except Exception as err:
                    self._send_json(502, {"error": f"Live Gemini call failed: {err}"})
                    return

            chosen_surface_id, macro_messages, prior_surfaces = (
                session_tracker.wrap_component_messages(
                    session_id,
                    macro_component,
                    surface_id=req_surface_id,
                    replace_surface=replace_surface,
                )
            )
            try:
                lowered = a2ui_macros.expand_macro_messages(macro_messages)
                validated = deploy_agent.validate_a2ui_payload(
                    lowered, active_surface_ids=prior_surfaces
                )
            except Exception as err:
                self._send_json(422, {"error": f"A2UI v1.0 validation failed: {err}"})
                return

            session_tracker.commit(session_id, validated)
            expanded_count = sum(
                len(m.get("updateComponents", {}).get("components", []))
                for m in validated
            )
            self._send_json(
                200,
                {
                    "reply": reply,
                    "backend_mode": backend_mode,
                    "model_used": model_used,
                    "macro_name": macro_component.get("component", target_macro),
                    "surface_id": chosen_surface_id,
                    "input_component_count": 1,
                    "expanded_component_count": expanded_count,
                    "compression_ratio": float(expanded_count),
                    "macro_messages": macro_messages,
                    "expanded_messages": validated,
                },
            )

    return InspectorHandler


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        description="Run the local A2UI v1.0 Macro & Wire Inspector server."
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help="Interface to bind (defaults to 127.0.0.1 for local-only safety).",
    )
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="TCP port to listen on."
    )
    parser.add_argument(
        "--enable-remote-stream-assist",
        action="store_true",
        help=(
            "Explicitly allow callers to request remote Discovery Engine streamAssist."
        ),
    )
    args = parser.parse_args(argv)

    handler_cls = create_handler_class(
        enable_remote_stream_assist=args.enable_remote_stream_assist
    )
    server = http.server.ThreadingHTTPServer((args.host, args.port), handler_cls)
    print(f"Serving A2UI v1.0 Macro & Wire Inspector on http://{args.host}:{args.port}")
    with server:
        server.serve_forever()


if __name__ == "__main__":
    main()
