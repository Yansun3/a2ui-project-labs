# Campaign Studio & Asset Studio (A2UI v1.0 Macros + Google ADK)

## Overview

This sample demonstrates how a multi-agent **Google ADK** marketing assistant emits compact,
1-node **A2UI v1.0 declarative macros** that lower server-side through the official
`a2ui.transformers.macros.MacroExpander` into validated primitive components:

- **10 domain macros (`a2ui_macros.py`)** built directly on `@macro`, `MacroExpander`, and
  `a2ui.builder.v1_0.ComponentBuilderNode` — covering Trend Discovery (`TopTrendsBoard`,
  `TrendExplanationCanvas`, `TrendInsightCard`), Creative Asset Studio & Compliance Review
  (`AssetStudioCanvas`, `AssetApprovalCard`), and full-funnel Campaign Orchestration
  (`CampaignStudioShell`, `CampaignOverviewBoard`, `PersonaInsightsCard`, `CreativeBriefCard`,
  `CampaignOptimizationPanel`).
- **Strict A2UI v1.0 validation (`deploy_agent.py`)** using official `Catalog.from_json`,
  `PayloadValidator(..., config=STRICT_VALIDATION)`, `RendererState` topology checking, and the
  official `agent_to_renderer.json` Draft 2020-12 envelope schema (failing loudly with zero shallow
  fallback).
- **ADK orchestration via `sub_agents` transfer** with a registered `FunctionTool(emit_a2ui)` and
  synthesized inference-catalog JSON Schemas injected into each specialist's prompt.
- **Per-turn A2A v1.0 capability negotiation** via `message.metadata["a2uiRendererCapabilities"]`
  and `a2uiRendererDataModel` (no shared `/tmp` metadata files) and strict `surfaceId` uniqueness.
- **Local Macro & Wire Inspector (`interactive_demo.py`)** — a lightweight, DOM-safe
  (`textContent` / `addEventListener` / strict `http:` & `https:` URL validation) web UI for
  inspecting 1-node macro inputs alongside lowered A2UI v1.0 wire payloads.

> **Important note on rendering:** The bundled `interactive_demo.py` UI is a **macro expansion and
> wire inspector / structured preview**, **not** a native A2UI renderer. Native rendering requires a
> compliant A2UI v1.0 host implementing the composite catalog components (such as Gemini Enterprise
> or a custom component mapping).

> **Note on the `v1_0` catalog URI:** `config/agent_card.json` and `a2ui_macros.py` use
> `https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json` as the
> `catalogId` identifier inside `supportedCatalogIds`. Because that `v1_0` URL is not yet publicly
> hosted on `gstatic.com` (currently returning HTTP 404 while `v0_9` is live), this sample loads the
> full catalog schema from the bundled local `gemini_enterprise_composite_catalog.json` file.

## Prerequisites

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/) (recommended; matches repository CI) or `pip`
- Optional: `GEMINI_API_KEY` if you opt in to live Gemini calls in the inspector

## Installation

Using `uv`:

```bash
cd samples/campaign-studio-a2ui
uv sync
```

Or using `pip`:

```bash
cd samples/campaign-studio-a2ui
pip install -r requirements.txt
```

Optional extras in `pyproject.toml`:

- `deploy`: Vertex AI Agent Engine & Google Auth (`uv sync --extra deploy`). Note that `a2a-sdk`
  is pinned to `>=0.3.11,<1.0` for compatibility with Vertex AI's A2A template (`TransportProtocol`).
- `mcp`: Local mock trends MCP server (`uv sync --extra mcp`).

## Running the Sample

### 1. Run Automated Tests (Hermetic, Offline by Default)

```bash
uv run --with pytest pytest
```

Default tests run with `use_live_gemini=False` and strip live credential environment variables so no
paid API calls are made. Live API smoke tests (if added) use the `-m live` marker.

### 2. Inspect the Deployment Spec (`--dry_run`)

```bash
uv run python deploy_agent.py --dry_run
```

### 3. Launch the Local Macro & Wire Inspector

```bash
uv run python interactive_demo.py
```

Open `http://127.0.0.1:8895`. Security defaults:

- Binds `127.0.0.1` only (pass `--host` explicitly to bind another interface).
- Same-origin responses only (no wildcard CORS header).
- Request bodies capped at 1 MiB.
- `use_live_gemini` defaults to `false` (enable via the opt-in checkbox when `GEMINI_API_KEY` is
  set; fallback is capped at 1 secondary model on HTTP `404` only, and Veo never retries after a
  timeout).
- Remote Discovery Engine `streamAssist` calls (and `gcloud` shell-outs) are removed from the local
  HTTP server; use `verify_stream_assist.py` directly with explicit credentials.

### 4. Optional: Discovery Engine Registration & Verification

Pass the OAuth client secret via `OAUTH_CLIENT_SECRET` (or enter it interactively when prompted; no
plaintext `--client_secret` CLI flag):

```bash
export OAUTH_CLIENT_SECRET="..."
uv run --extra deploy python setup_discovery_engine.py \
  --project YOUR_PROJECT_ID \
  --project_number YOUR_PROJECT_NUMBER \
  --app_id YOUR_APP_ID \
  --agent_id YOUR_AGENT_ID \
  --reasoning_engine_id YOUR_REASONING_ENGINE_ID \
  --client_id YOUR_OAUTH_CLIENT_ID
```

Verify a deployed endpoint:

```bash
uv run --extra deploy python verify_stream_assist.py \
  --project YOUR_PROJECT_ID \
  --app_id YOUR_APP_ID \
  --agent_id YOUR_AGENT_ID
```

## Project Files

- `a2ui_macros.py` — Typed `ComponentBuilderNode` subclasses, 10 `@macro` definitions, and
  `MacroExpander` helpers.
- `deploy_agent.py` — Strict A2UI v1.0 validator, per-turn capability negotiation, `emit_a2ui`
  `FunctionTool`, ADK orchestrator (`sub_agents`), bounded model helpers, and AgentCard builder.
- `interactive_demo.py` — Local DOM-safe macro expansion & wire inspector HTTP server.
- `test_pipeline.py` — Hermetic pytest suite (positive + negative validation & HTTP tests).
- `config/agent_card.json` — A2A AgentCard metadata using v1.0 `supportedCatalogIds`.
- `gemini_enterprise_composite_catalog.json` — Bundled local A2UI v1.0 composite catalog schema.
- `skills/campaign-studio-a2ui/SKILL.md` — Agent skill instructions using v1.0 metadata keys.
- `setup_discovery_engine.py`, `verify_stream_assist.py`, `mock_mcp_server.py` — Optional cloud
  registration, probing, and local MCP scripts.
