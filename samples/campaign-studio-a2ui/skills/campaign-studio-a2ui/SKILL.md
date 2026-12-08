---
name: campaign-studio-a2ui
description: >-
  Authors interactive Marketing Campaign Studio and Creative Asset Studio surfaces using A2UI v1.0
  declarative macros (TrendExplanationCanvas, TopTrendsBoard, TrendInsightCard, AssetStudioCanvas,
  CampaignStudioShell, CampaignOverviewBoard, PersonaInsightsCard, CreativeBriefCard,
  AssetApprovalCard, CampaignOptimizationPanel) lowered via `a2ui.transformers.macros.MacroExpander`.
  When NOT to use: plain-text tasks or turns where `a2uiRendererCapabilities` is absent.
---

# Campaign Studio & Asset Studio A2UI v1.0 Macro Skill (`campaign-studio-a2ui`)

## 1. Per-Turn A2UI v1.0 Capability Negotiation

Per the A2UI v1.0 A2A extension specification, read capability metadata **per turn** from the
incoming A2A message metadata (never from a shared file on disk):

1. Inspect `message.metadata["a2uiRendererCapabilities"]`. If absent for the current turn, **do not**
   emit `application/a2ui+json` parts; answer in plain text.
2. Confirm that `"1.0"` is supported and that
   `"https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json"` is
   listed in `supportedCatalogIds` (the full JSON Schema is bundled locally in
   `gemini_enterprise_composite_catalog.json` while the hosted `v1_0` URL on `gstatic.com` is not yet
   published).
3. Read `message.metadata.get("a2uiRendererDataModel")` to preserve existing surface state across
   turns.

## 2. Surface Lifecycle Rules (v1.0 Strict Uniqueness)

- `createSurface.surfaceId` MUST be globally unique for the renderer's lifetime.
- On **follow-up turns** editing an active surface, send `updateComponents` and/or `updateDataModel`
  without repeating `createSurface`.
- When replacing a surface entirely, emit `deleteSurface` first or allocate a new unique `surfaceId`.

## 3. Authoring Macros via `emit_a2ui`

Every macro invocation requires a unique `id` and is lowered server-side through
`a2ui.transformers.macros.MacroExpander` into validated primitive components.

### Scenario 1: Trend Discovery & Deep-Dive (`TrendExplanationCanvas`)

```json
[
  {
    "version": "1.0",
    "createSurface": {
      "surfaceId": "trend-explanation-1",
      "catalogId": "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json"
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
          "summary": "Official debut collaboration driving strong collector and anime creator velocity.",
          "key_identifiers": "#LEGODragonBall, #Shenron, #LEGO11390",
          "user_participation": "Adult collectors and reviewers sharing build walkthroughs.",
          "audience_profile": "Adult anime fans and collector-tier builders (18+).",
          "timeline": "Teased late September 2026; launched Q4 2026."
        }
      ]
    }
  }
]
```

### Scenario 2: Creative Asset Studio & Compliance Review (`AssetStudioCanvas`)

```json
[
  {
    "version": "1.0",
    "createSurface": {
      "surfaceId": "asset-studio-1",
      "catalogId": "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json"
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
          "compliance_summary": "1 Critical · 1 Suggestion · 1 Aligned"
        }
      ]
    }
  }
]
```

### Full 6-Tab Workspace (`CampaignStudioShell`)

For end-to-end orchestration across **Overview**, **Explore Trends**, **Personas**, **Campaign
Brief**, **Assets & Approvals**, and **Optimize & MMM**, emit `CampaignStudioShell` (or individual
stage macros: `CampaignOverviewBoard`, `TopTrendsBoard`, `PersonaInsightsCard`, `CreativeBriefCard`,
`AssetApprovalCard`, `CampaignOptimizationPanel`).

## 4. Inbound Actions & Validation Self-Healing

- Handle inbound `action` envelopes (`saveTrendToSources`, `selectPlatformFilter`, `click_trend`,
  `generateBrandSafeRemix`, `approveBrief`, `approveCreativeAsset`, `applyMmmOptimization`) by
  emitting `updateComponents` / `updateDataModel` on the target `surfaceId`.
- If a renderer reports `{"version": "1.0", "error": {"code": "VALIDATION_FAILED", ...}}`, fix the
  reported path and re-call `emit_a2ui`.
