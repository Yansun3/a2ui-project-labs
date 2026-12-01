# Marketing Campaign Studio & Asset Studio (A2UI v0.9 Macros + Gemini Enterprise)

> **Experimental Lab Sample** — Provided for demonstration, learning, and
> prototyping with **A2UI v0.9 Macros**, **Google ADK**, **Google GenAI**, and
> **Gemini Enterprise**. Runs locally in under 2 minutes with **zero API keys**,
> and optionally connects to live Gemini, Imagen, Veo, YouTube Data API v3, and
> Vertex AI Agent Engine + Gemini Enterprise.

---

## What This Demo Shows

Raw A2UI v0.9 surfaces for complex enterprise dashboards often require an LLM to
emit **60–130+ low-level layout primitives** per turn. This lab demonstrates the
**A2UI Declarative Macro pattern** (`@macro` + `MacroExpander` in
`a2ui_macros.py`):

1.  The agent emits a **single high-level macro component** (such as
    `TrendExplanationCanvas`, `AssetStudioCanvas`, or `CampaignStudioShell`) via
    `emit_a2ui`.
2.  `MacroExpander.transform_to_transport()` deterministically compiles that
    1-node macro into validated A2UI v0.9 primitive components (`Canvas`,
    `MaterialTabs`, `MaterialCard`, `VegaChart`, `MaterialGridList`,
    `MaterialTable`) targeting the publicly hosted Gemini Enterprise Composite
    Catalog
    (`https://www.gstatic.com/vertexaisearch/a2ui/v0_9/gemini_enterprise_composite_catalog.json`).
3.  `separate_a2ui_data_from_text` splits conversational prose (`TextPart`) from
    validated A2UI payloads (`application/json+a2ui`) for streaming into the
    bundled interactive web app or Gemini Enterprise `streamAssist`.

```text
User Prompt / Inbound A2UI Action
              │
              ▼
  MarketingOrchestrator (Google ADK LlmAgent · Gemini 3.8 Flash / configurable)
  ├── TrendExplorer        -> TrendExplanationCanvas / TopTrendsBoard
  ├── PersonaResearcher    -> PersonaInsightsCard
  ├── AssetGenerator       -> AssetStudioCanvas / CreativeBriefCard (Imagen 4 / Gemini Image + Veo 3.1)
  ├── AssetReviewer        -> 12-Point Brand & Legal Compliance Audit
  ├── CampaignOptimizer    -> CampaignOptimizationPanel (MMM)
  └── AssetUploader        -> Activation & 82-Language Localization Handoff
              │
              ▼
  A2UI Macro Compiler (a2ui_macros.py · MacroExpander + emit_a2ui)
  ├── 1-Node @macro Input -> Validated A2UI v0.9 Composite Catalog Components
  └── separate_a2ui_data_from_text -> TextPart + InlineData (application/json+a2ui)
              │
              ├──▶ Local Web Demo (interactive_demo.py on http://localhost:8895)
              └──▶ Optional: Vertex AI Agent Engine -> Gemini Enterprise (streamAssist)
```

---

## Quick Start: Run Locally in 2 Minutes (No API Keys Required)

Every test, macro expansion, and interactive browser walkthrough works out of
the box with deterministic grounded demo data—no Google Cloud project or API
keys required.

### 1. Prerequisites

-   **Python 3.10+** (`python3 --version`)
-   `pip` and `venv`

### 2. Install Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Run the Automated Test Suite

Verify A2UI macro compilation, schema validation, ADK response splitting, both
demo scenarios, deployment dry-run spec, and live HTTP endpoints:

```bash
python test_pipeline.py
```

**Expected output:**

```text
=== All Scenario 1 & 2 and A2UI v0.9 Macro Tests Passed! ===
```

### 4. Verify the Deployment Manifest (Dry Run)

Validate the 6-subagent ADK orchestrator, registered A2UI macros, and A2A
`AgentCard` locally without touching Google Cloud:

```bash
python deploy_agent.py --dry_run
```

**Expected output:** A JSON manifest showing
`"orchestrator_name": "MarketingOrchestrator"`, 6 subagents, all 10 registered
macros, and `"a2a_agent_ready": true`.

### 5. Launch the Interactive Web Demo

```bash
python interactive_demo.py --port=8895
```

**Expected output:**

```text
Serving Campaign Studio A2UI v0.9 Macro Interactive Demo on http://[::]:8895 (dual-stack IPv6/IPv4)
```

Open **http://localhost:8895** in your browser.

---

## Interactive Walkthrough: What to Try in the Browser

### Scenario 1 — Trend Discovery & Deep-Dive (`TrendExplanationCanvas`)

1.  **Explore Trends Dashboard**: Filter breakout trends by **Region**,
    **Audience**, **Product**, and **Categories** across 10 curated signals with
    30-day sparklines, or click any trend card (such as *Lego Dragon Ball
    Shenron Set*).
2.  **Custom Free-Text Prompt & Model Picker**: Pick any supported Gemini model
    (`gemini-3.8-flash`, `gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-argon`,
    `gemini-4-carbon`, `gemini-3.6-flash`, `gemini-3.1-pro-preview`,
    `gemini-2.5-flash`, or `+ Custom model ID…`) in the prompt bar, then type
    any topic (e.g., `"Analyze the Matcha Espresso Tonic trend"`) to dynamically
    generate a new `TrendExplanationCanvas` surface.
3.  **About Tab & Sources Drawer**: Inspect curated YouTube reviews, executive
    **Summary**, **Key identifiers**, **User participation**, **Audience
    profile**, **Timeline**, and the expandable 6-source citation drawer
    (filtered by `is_grounded_deep_url` and `is_exact_video_url`).
4.  **Engagement Tab**: Explore the 30-day Vega-Lite velocity chart (separating
    verified **Volume** from the 3-day **Processing** window) and 40 ranked
    social video posts with **All / YouTube / TikTok** platform filters and
    comment sentiment analysis.

### Scenario 2 — Creative Asset Studio & 12-Point Compliance (`AssetStudioCanvas`)

1.  Switch to **Scenario 2: Creative Asset Studio** from the walkthrough bar.
2.  **Guided Multi-Condition Composer & Model Selectors**: Choose from **15 Ad
    Format Schemas** (`Demand Gen (single image)`, `Performance Max`,
    `Display Ad`, `Youtube Video Script`, etc.), **20 Brand Guidelines**, **4
    Aspect-Ratio Safe-Zone Templates** (`1.91:1`, `1:1`, `4:5`, `9:16`), visual
    **References**, **82 Supported Languages**, and independent **Gemini**,
    **Image** (Imagen 4 / Gemini Native Image), and **Veo** model pickers (plus
    an opt-in **Live Veo MP4** toggle and `+ Custom model ID…` entry), then
    click **Generate**.
3.  **Preview & Variant Grid**: Inspect generated multi-ratio image variants,
    animated video storyboards or live Veo MP4 previews, and character-validated
    ad headlines/descriptions.
4.  **3-Tab Governance Inspector (`Compliance`, `Versions`, `Details`)**: Review
    the **12-Point Brand & Legal Compliance Audit** (`Claims Check`,
    `Ads Claims`, `IP, Likeness, & Third-Party Allusions`, `Imagery`,
    `Product Fidelity`, `Color`, `Typography`, `Localization`, `Spelling/Typo`,
    `Tone of Voice`, `Is the text easy to read?`, `Visual Fidelity`), revision
    history, and design reasoning.

### Quick Terminal API Smoke Tests

While `interactive_demo.py` is running on port `8895`, you can also verify the
JSON APIs directly:

```bash
# Initial Scenario 1 + Scenario 2 A2UI payload
curl -s http://localhost:8895/api/payload | python3 -m json.tool | head -n 25

# Scenario 1: Custom trend query -> TrendExplanationCanvas macro
curl -s -X POST http://localhost:8895/api/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Analyze the Matcha Espresso Tonic trend", "use_live_gemini": false}' \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['active_macro'], d['expanded_count'], d['profile']['trend_name'])"

# Scenario 2: Creative Asset Studio -> AssetStudioCanvas macro (10 variants, 12 checks)
curl -s -X POST http://localhost:8895/api/asset_studio \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Generate Demand Gen assets for Labubu 2027 Launch", "ad_format": "Demand Gen (single image)", "brand_guideline": "Ads", "language": "English (US)", "use_live_gemini": false}' \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['active_macro'], len(d['variants']), 'variants,', len(d['compliance_checks']), 'compliance checks')"
```

--------------------------------------------------------------------------------

## Optional: Enable Live Gemini, Imagen, Veo & YouTube APIs

To generate live LLM responses, studio images (**Imagen 4** or **Gemini Native
Image**), animated video storyboards or live **Veo 3.1** MP4 clips, and live
YouTube search grounding, export **either** a Gemini API key or Vertex AI
credentials before starting `interactive_demo.py`:

### Option A — Google AI Studio API Key (Fastest)

```bash
export GEMINI_API_KEY="your-gemini-api-key"
export YOUTUBE_API_KEY="your-youtube-data-api-v3-key"  # Optional: live YouTube video grounding
python interactive_demo.py --port=8895
```

### Option B — Vertex AI via Application Default Credentials

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
export GOOGLE_CLOUD_LOCATION="us-central1"
python interactive_demo.py --port=8895
```

### Selecting the Latest Gemini, Imagen / Gemini Image & Veo Models

You can switch models live in the browser UI (each dropdown also includes
**`+ Custom model ID…`** for newly released models) or configure startup
defaults via environment variables. Automatic fallback cascades ensure requests
degrade cleanly if a preview model is unavailable for your key or region:

-   **Gemini (`GEMINI_MODEL`, default `gemini-3.8-flash`)**: Supports
    `gemini-3.8-flash`, the **Gemini 4** lineup (`gemini-4-hydrogen`,
    `gemini-4-neon`, `gemini-4-argon`, `gemini-4-carbon`), `gemini-3.6-flash`,
    `gemini-3.1-pro-preview`, `gemini-2.5-flash`, or any custom Gemini model ID.
-   **Image Generation (`IMAGEN_MODEL`, default `gemini-3.1-flash-image`)**:
    Supports **Gemini Native Image** (`gemini-3.1-flash-image`,
    `gemini-3-pro-image` via `generate_content` with
    `response_modalities=["IMAGE", "TEXT"]` — works on both Google AI Studio and
    Vertex AI), **Imagen 4** (`imagen-4.0-generate-001`,
    `imagen-4.0-fast-generate-001`, `imagen-4.0-ultra-generate-001` via
    `generate_images` on Vertex AI), and Imagen 3 legacy fallbacks.
-   **Video Generation (`VEO_MODEL`, default `veo-3.1-fast-generate-001`)**:
    Supports **Veo 3.1 GA** (`veo-3.1-fast-generate-001`,
    `veo-3.1-generate-001`, `veo-3.1-lite-generate-001`),
    `veo-3.0-generate-001`, and `veo-2.0-generate-001`. To keep interactive
    turns fast by default, Scenario 2 renders a Gemini-directed animated
    storyboard; check **Live Veo MP4** in the Studio toolbar (or export
    `ENABLE_LIVE_VEO=1`) to invoke live `generate_videos` MP4 synthesis with
    in-browser HTML5 `<video>` playback.

```bash
# Example: pin latest Gemini 4, Gemini 3 Pro Image / Imagen 4, and Veo 3.1 GA
export GEMINI_MODEL="gemini-4-hydrogen"
export IMAGEN_MODEL="gemini-3-pro-image"       # or imagen-4.0-generate-001 on Vertex AI
export VEO_MODEL="veo-3.1-fast-generate-001"   # or veo-3.1-generate-001
export ENABLE_LIVE_VEO=1
python interactive_demo.py --port=8895
```

### Environment Variables Reference

Variable                                                                     | Required? | Default                        | Purpose
:--------------------------------------------------------------------------- | :-------- | :----------------------------- | :------
`GEMINI_API_KEY` (or `GOOGLE_API_KEY`)                                       | Optional  | *(unset)*                      | Enables live Gemini / Gemini Image / Veo via Google AI Studio
`GOOGLE_CLOUD_PROJECT`                                                       | Optional  | *(unset)*                      | Enables live Vertex AI calls when `GEMINI_API_KEY` is unset
`GOOGLE_CLOUD_LOCATION`                                                      | Optional  | `us-central1`                  | Vertex AI region for live model calls and deployment
`GEMINI_MODEL`                                                               | Optional  | `gemini-3.8-flash`             | Default Gemini model ID (overridable in UI or via `deploy_agent.py --model`)
`GEMINI_PRO_MODEL`                                                           | Optional  | `gemini-4-argon`               | Pro/reasoning-tier Gemini fallback model ID in the cascade
`IMAGEN_MODEL`                                                               | Optional  | `gemini-3.1-flash-image`       | Default Gemini Native Image or Vertex AI Imagen 4 (`imagen-4.0-generate-001`) model ID
`VEO_MODEL`                                                                  | Optional  | `veo-3.1-fast-generate-001`    | Default Veo 3.1 / 3.0 / 2.0 video generation model ID
`ENABLE_LIVE_VEO`                                                            | Optional  | `false`                        | Set to `1`/`true` to run live Veo `generate_videos` MP4 synthesis by default in Scenario 2
`YOUTUBE_API_KEY`                                                            | Optional  | *(unset)*                      | Enables live YouTube Data API v3 video grounding
`PORT`                                                                       | Optional  | `8895`                         | HTTP port for `interactive_demo.py` (overridden by `--port`)
`A2UI_METADATA_PATH`                                                         | Optional  | `<tempdir>/a2ui_metadata.json` | Per-turn A2UI client capabilities metadata file
`GCP_PROJECT_NUMBER`, `DISCOVERY_ENGINE_APP_ID`, `DISCOVERY_ENGINE_AGENT_ID` | Optional  | *(unset)*                      | Connects `interactive_demo.py` to a deployed Gemini Enterprise Remote Agent

--------------------------------------------------------------------------------

## Optional: Deploy as a 3P Remote A2A Agent in Gemini Enterprise

Third-party developers can deploy this exact multi-agent system to **Vertex AI
Agent Engine (Reasoning Engine)** and connect it to **Gemini Enterprise** using
standard public Google Cloud APIs.

### Prerequisites

1.  A Google Cloud project with billing enabled and an existing Gemini
    Enterprise (Discovery Engine) app.
2.  Enable required APIs and authenticate:

    ```bash
    gcloud auth application-default login
    gcloud config set project <YOUR_PROJECT_ID>
    gcloud services enable aiplatform.googleapis.com discoveryengine.googleapis.com
    ```
3.  Create a Cloud Storage staging bucket (if you do not already have one):

    ```bash
    gcloud storage buckets create gs://<YOUR_PROJECT_ID>-agent-staging --location=us-central1
    ```
4.  Create an **OAuth 2.0 Web Client** in Google Cloud Console with authorized
    redirect URI:
    `https://vertexaisearch.cloud.google.com/static/oauth/oauth.html`

### Step 1: Deploy to Vertex AI Reasoning Engine

```bash
python deploy_agent.py \
  --project=<YOUR_PROJECT_ID> \
  --location=us-central1 \
  --staging_bucket=gs://<YOUR_PROJECT_ID>-agent-staging \
  --model=gemini-3.8-flash
```

Copy the numeric `<REASONING_ENGINE_ID>` printed at the end of
`REASONING_ENGINE_RESOURCE_NAME=projects/.../reasoningEngines/<REASONING_ENGINE_ID>`.

### Step 2: Register OAuth & Link Gemini Enterprise Remote Agent

```bash
python setup_discovery_engine.py \
  --project=<YOUR_PROJECT_ID> \
  --project_number=<YOUR_PROJECT_NUMBER> \
  --app_id=<DISCOVERY_ENGINE_APP_ID> \
  --agent_id=<REMOTE_AGENT_ID> \
  --reasoning_engine_id=<REASONING_ENGINE_ID> \
  --client_id=<OAUTH_CLIENT_ID> \
  --client_secret=<OAUTH_CLIENT_SECRET>
```

This creates the Discovery Engine OAuth authorization resource and registers the
A2A endpoint advertising the A2UI v0.9 extension
(`https://a2ui.org/a2a-extension/a2ui/v0.9`) with the public composite catalog
URL.

### Step 3: Verify A2UI v0.9 Streaming via `streamAssist`

```bash
python verify_stream_assist.py \
  --project=<YOUR_PROJECT_ID> \
  --app_id=<DISCOVERY_ENGINE_APP_ID> \
  --agent_id=<REMOTE_AGENT_ID> \
  --query="Tell me more about the trend Lego Dragon Ball Shenron Set"
```

### Step 4 (Optional): Run the Standalone Trends MCP Tool Server

```bash
python mock_mcp_server.py
```

Starts a local FastMCP simulator on `http://0.0.0.0:8080` exposing simulated
trend search tools (`retrieve_trending_searches`, `retrieve_top_searches`,
`retrieve_trends_for_queries`).

---

## Repository Structure

```text
├── README.md                                # Setup, walkthrough, and deployment guide
├── requirements.txt                         # Public PyPI dependencies
├── a2ui_macros.py                           # A2UI v0.9 @macro engine & 10 Campaign/Asset Studio macros
├── deploy_agent.py                          # ADK multi-agent orchestrator, emit_a2ui, grounding & Vertex AI deploy
├── interactive_demo.py                      # Standalone Scenario 1 & Scenario 2 interactive web server
├── test_pipeline.py                         # Unit, macro conformance, dry-run & live HTTP integration tests
├── mock_mcp_server.py                       # Optional FastMCP sample trends tool server
├── setup_discovery_engine.py                # OAuth 2.0 & Discovery Engine Remote Agent registration
├── verify_stream_assist.py                  # Discovery Engine StreamAssist A2UI v0.9 verification prober
├── gemini_enterprise_composite_catalog.json # Local copy of the public A2UI v0.9 composite catalog schema
├── config/
│   └── agent_card.json                      # A2A Agent Card specification
└── skills/
    └── campaign-studio-a2ui/
        └── SKILL.md                         # Agent skill prompt instructions for Campaign Studio A2UI macros
```

---

## Troubleshooting

-   **Port `8895` already in use**: Pass a different port with
    `python interactive_demo.py --port=8900` (or `PORT=8900`).
-   **Running without Vertex AI extras**: `interactive_demo.py`,
    `test_pipeline.py`, and `deploy_agent.py --dry_run` run locally without a
    GCP project. Full Vertex AI deployment requires
    `pip install "google-cloud-aiplatform[agent_engines,adk]>=1.90.0"`.
-   **Using outside Gemini Enterprise**: The macros emit components from the
    publicly hosted Gemini Enterprise v0.9 Composite Catalog (`Canvas`,
    `MaterialTabs`, `MaterialCard`, `VegaChart`, `MaterialGridList`,
    `MaterialTable`). They render natively inside Gemini Enterprise and inside
    the bundled `interactive_demo.py` client. To render inside a standalone
    Basic Catalog client (e.g., an A2UI Lit/React starter app), map the macro
    return builders in `a2ui_macros.py` to Basic Catalog primitives (`Card`,
    `Column`, `Row`, `Text`, `Button`, `Image`).

--------------------------------------------------------------------------------

## License

Licensed under the Apache License, Version 2.0. See the repository root
`LICENSE` file for details.
