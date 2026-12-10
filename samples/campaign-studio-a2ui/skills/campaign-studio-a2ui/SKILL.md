---
name: campaign-studio-a2ui
description: >-
  Authors interactive Marketing Campaign Studio and Creative Asset Studio surfaces using A2UI v1.0
  declarative macros (TrendExplanationCanvas, TopTrendsBoard, TrendInsightCard, AssetStudioCanvas,
  CampaignStudioShell, CampaignOverviewBoard, PersonaInsightsCard, CreativeBriefCard,
  AssetApprovalCard, CampaignOptimizationPanel), Express DSL, and two-way `@path` data bindings.
  When NOT to use: plain-text tasks or turns where `a2uiRendererCapabilities["1.0"]` is absent.
---

# Campaign Studio & Asset Studio A2UI v1.0 Macro Skill (`campaign-studio-a2ui`)

## 1. Per-Turn A2UI v1.0 Capability Negotiation

Per the A2UI v1.0 A2A extension specification, read capability metadata **per turn** using the
official SDK helpers (`renderer_capabilities_from_message` / `read_renderer_capabilities` and
`resolve_catalogs`):

1. Inspect `message.metadata["a2uiRendererCapabilities"]`. A missing, unversioned, or non-`"1.0"`
   entry means A2UI is disabled for that turn — clear the session's `A2uiProcessorStore` slot and
   answer in plain text.
2. Confirm `"https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json"`
   is negotiated (the full schema is bundled locally in `gemini_enterprise_composite_catalog.json`
   while the hosted `v1_0` URL on `gstatic.com` is not yet published).
3. Read `message.metadata.get("a2uiRendererDataModel")` to preserve interactive control state across
   turns.

## 2. Surface Lifecycle & Two-Way `@path` Sync

- `createSurface.surfaceId` MUST be globally unique for the renderer's lifetime.
- Set `"sendDataModel": true` on interactive surfaces and emit initial `updateDataModel` messages to
  seed control paths (`/mmm/total_budget_k`, `/trend/active_tab`, `/trend/platform`,
  `/studio/active_tab`, `/asset_studio/active_tab`).
- On **follow-up turns**, emit `updateComponents` (including incremental non-root updates) and/or
  `updateDataModel` (using `"value": null` to delete a key) without repeating `createSurface`.
- When replacing a surface entirely, emit `deleteSurface` first and allocate a new unique
  `surfaceId`.

## 3. Authoring Macros via `SendA2uiToClientToolset` & Express DSL

All 10 macros are pure, fixture-free templates — always supply real rows (`variants`,
`compliance_checks`, `channels`, `social_posts`, `velocity_points`) instead of relying on defaults.
Every macro requires a unique `id` and is lowered server-side through `MacroExpander` into validated
primitive components.

### Trend Deep-Dive (`TrendExplanationCanvas`)

```json
[
  {
    "version": "1.0",
    "createSurface": {
      "surfaceId": "trend-explanation-1",
      "catalogId": "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json",
      "sendDataModel": true
    }
  },
  {
    "version": "1.0",
    "updateComponents": {
      "surfaceId": "trend-explanation-1",
      "components": [
        {
          "id": "root",
          "component": "TrendExplanationCanvas",
          "trend_name": "LEGO Icons Dragon Ball Shenron Set",
          "growth_badge": "+240% search growth",
          "summary": "Official debut collaboration driving strong collector velocity.",
          "key_identifiers": "#LEGODragonBall, #Shenron",
          "user_participation": "Adult collectors and reviewers sharing build walkthroughs.",
          "audience_profile": "Adult anime fans and collector-tier builders (18+).",
          "timeline": "Teased late September 2026; launched Q4 2026.",
          "tab_path": "/trend/active_tab",
          "platform_path": "/trend/platform"
        }
      ]
    }
  },
  {
    "version": "1.0",
    "updateDataModel": {
      "surfaceId": "trend-explanation-1",
      "path": "/trend/platform",
      "value": "all"
    }
  }
]
```

### Creative Asset Studio (`AssetStudioCanvas`)

```json
[
  {
    "version": "1.0",
    "createSurface": {
      "surfaceId": "asset-studio-1",
      "catalogId": "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json",
      "sendDataModel": true
    }
  },
  {
    "version": "1.0",
    "updateComponents": {
      "surfaceId": "asset-studio-1",
      "components": [
        {
          "id": "root",
          "component": "AssetStudioCanvas",
          "campaign_name": "Demand Gen Single Image Launch",
          "ad_format": "Demand Gen (single image)",
          "brand_guideline": "Core Brand Guidelines",
          "language": "English (US)",
          "headline": "Build Stories That Stand Out",
          "description": "Reach high-intent audiences with multi-ratio creative assets.",
          "compliance_summary": "Pending review",
          "tab_path": "/asset_studio/active_tab"
        }
      ]
    }
  }
]
```

### Nested 6-Tab Workspace (`CampaignStudioShell`)

`CampaignStudioShell` directly composes `CampaignOverviewBoard`, `TrendInsightCard`,
`PersonaInsightsCard`, `CreativeBriefCard`, `AssetApprovalCard`, and `CampaignOptimizationPanel`,
sharing `budget_path` across the overview KPI tile and MMM slider.

## 4. Inbound Actions & Validation Self-Healing

- Handle inbound `action` envelopes (`saveTrendToSources`, `selectPlatformFilter`, `click_trend`,
  `selectPersona`, `approveBrief`, `approveCreativeAsset`, `generateBrandSafeRemix`,
  `copyAllCompliance`, `applyMmmOptimization`) by emitting `updateComponents` / `updateDataModel` on
  the target `surfaceId`. External video links use the client-side `openUrl` function call.
- If validation returns a tool error or the renderer reports
  `{"version": "1.0", "error": {"code": "VALIDATION_FAILED", ...}}`, fix the reported path and retry
  the tool call.
