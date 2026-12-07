---
name: campaign-studio-a2ui
description: >-
  Renders interactive Campaign Studio Trend Discovery & Deep-Dive Analysis surfaces (TrendExplanationCanvas, TopTrendsBoard, TrendInsightCard), Creative Asset Studio & Compliance Review surfaces (AssetStudioCanvas), and a 6-tab Campaign Studio workspace (CampaignStudioShell, CampaignOverviewBoard, PersonaInsightsCard, CreativeBriefCard, AssetApprovalCard, CampaignOptimizationPanel) using A2UI v1.0 Macros and the composite component catalog. Use when a user asks to discover or explore cultural trends, inspect grounded source citations, view 30-day trend engagement velocity and ranked social video posts, generate multi-aspect-ratio ad variants across 82 languages, run a 12-point brand and legal compliance audit, draft a Master Campaign Brief, or run Marketing Mix Modeling (MMM) optimization. When NOT to use: Do NOT use for non-marketing tasks, plain-text code debugging, or environments where A2UI v1.0 capability metadata is unavailable.
---

# Campaign Studio & Creative Asset Studio A2UI v1.0 Macro Skill (`campaign-studio-a2ui`)

## 1. Per-Turn A2UI Capability & Surface Inspection

At the start of each turn, the agent runtime exposes client A2UI capability
metadata (defaulting to `$TMPDIR/a2ui_metadata.json` or `A2UI_METADATA_PATH`).

Before calling `emit_a2ui`:

1.  Inspect `clientCapabilities["1.0"].supportedCatalogIds` and verify that
    `"https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json"`
    is advertised by the client.
2.  Inspect `clientDataModel.surfaces` to preserve existing Campaign Studio
    state across follow-up turns.

## 2. Demo Scenario 1: Trend Discovery & Deep-Dive Analysis (`TrendExplanationCanvas`)

When a user clicks a trend card on the **Explore trends** dashboard
(`click_trend`) or submits a trend deep-dive prompt such as
`"Tell me more about the trend Lego Dragon Ball Shenron Set"`:

1.  **Synthesize Grounded Trend Intelligence**:
    -   **Top Curated Videos**: Curate representative video cards with channel
        name, relative timestamp, title/hashtags, view count, exact watch URL,
        and thumbnail URL.
    -   **Executive Summary & 4 Qualitative Pillars**: Synthesize a concise
        **Summary** alongside **Key identifiers**, **User participation**,
        **Audience profile**, and **Timeline**, grounding each section with
        inline publisher citation chips and an expandable **Sources**
        bibliography containing verified deep article and video URLs.
    -   **Engagement Velocity & 40 Ranked Social Posts**: Provide a trailing
        30-day relative engagement series (`0`–`100` scale separating verified
        **Volume** from the 3-day **Processing** window) and 40 relevancy-ranked
        short-form and long-form social video posts with platform filters
        (`All`, `YouTube`, `TikTok`), view counts, and comment sentiment
        summaries.
2.  **Invoke `emit_a2ui` with `TrendExplanationCanvas`**:

```json
[
  {
    "version": "1.0",
    "createSurface": {
      "surfaceId": "trend-explanation-surface",
      "catalogId": "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json"
    }
  },
  {
    "version": "1.0",
    "updateComponents": {
      "surfaceId": "trend-explanation-surface",
      "components": [
        {
          "id": "root",
          "component": "TrendExplanationCanvas",
          "trend_name": "Lego Dragon Ball Shenron Set",
          "summary": "The LEGO Icons Dragon Ball: Shenron & Goku set (11390) marks the official debut collaboration between the LEGO Group and Toei Animation...",
          "key_identifiers": "The trend is centered around hashtags such as #LEGODragonBall, #Shenron, #LEGO11390, and #Goku...",
          "user_participation": "Adult fans of LEGO (AFOLs), anime influencers, and toy reviewers are posting detailed first-look impressions...",
          "audience_profile": "The target audience is primarily adult anime fans and adult LEGO collectors (18+)...",
          "timeline": "Teased in late September 2026 and officially revealed on September 29, 2026..."
        }
      ]
    }
  }
]
```

## 3. Demo Scenario 2: Creative Asset Studio & Compliance Review (`AssetStudioCanvas`)

When a user requests multi-ratio creative generation, localization across 82
languages, or automated brand and legal compliance review, emit the
`AssetStudioCanvas` macro via `emit_a2ui`:

```json
[
  {
    "version": "1.0",
    "createSurface": {
      "surfaceId": "asset-studio-surface",
      "catalogId": "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json"
    }
  },
  {
    "version": "1.0",
    "updateComponents": {
      "surfaceId": "asset-studio-surface",
      "components": [
        {
          "id": "root",
          "component": "AssetStudioCanvas",
          "campaign_name": "Demand Gen (single image) — 2027 Launch",
          "ad_format": "Demand Gen (single image)",
          "brand_guideline": "Ads",
          "language": "English (US)",
          "headline": "Create Impact with Google Ads",
          "description": "Reach high-intent audiences with multi-ratio Demand Gen campaigns.",
          "selected_variant_name": "Image_Horizontal_Variant3",
          "selected_variant_dimensions": "1200 x 628",
          "selected_variant_image_url": "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=900",
          "compliance_summary": "3 Critical · 2 Suggestion · 7 Aligned"
        }
      ]
    }
  }
]
```

## 4. Authoring Full 6-Tab Campaign Studio Workspaces (`CampaignStudioShell`)

For full multi-agent campaign workflows across **Overview**, **Explore Trends**,
**Personas**, **Campaign Brief**, **Assets & Approvals**, and **Optimize &
MMM**, emit the `CampaignStudioShell` macro via `emit_a2ui`.

## 5. Handling Inbound A2UI User Actions & Validation Self-Healing

1.  **Inbound Button Actions (`User interacted with UI:`)**:
    -   When the user clicks an action button on the surface (`click_trend`,
        `saveTrendToSources`, `selectPlatformFilter`, `openCommentAnalysis`,
        `playVideo`, `openUploadAssetsModal`, `copyAllCompliance`,
        `uploadNewVersion`, `approveBrief`, `approveCreativeAsset`,
        `applyMmmOptimization`), `convert_a2ui_document_to_text` formats an
        inbound message prefixed with: `User interacted with UI:
        \n{"version":"1.0","action":{"name":"...","surfaceId":"...","sourceComponentId":"...","timestamp":"...","context":{...}}}`
    -   Route to the corresponding workflow stage, update `active_tab_index` and
        the data model, re-emit the updated surface via `emit_a2ui`, and
        summarize the action taken.
2.  **Client Validation Errors (`VALIDATION_FAILED`)**:
    -   If the client responds with
        `{"version":"1.0","error":{"code":"VALIDATION_FAILED",...}}`, inspect
        the offending path, repair the component or data model field, and
        re-invoke `emit_a2ui`.
