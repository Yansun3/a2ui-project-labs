# Campaign Studio & Asset Studio (A2UI v1.0 Macros + Express DSL + ADK/A2A)

## Overview

This sample demonstrates an end-to-end **A2UI v1.0** multi-agent marketing studio built directly on
the official Python SDK packages (`a2ui-agent-sdk`, `a2ui-adk[a2a]`, and `a2ui-a2a`):

- **10 pure, fixture-free domain macros (`a2ui_macros.py`)** built on `@macro`, `MacroExpander`, and
  typed `a2ui.builder.v1_0.ComponentBuilderNode` subclasses — with **nested macro composition**
  (`CampaignStudioShell` directly composes the 6 stage macros; `TopTrendsBoard` composes
  `TrendInsightCard`), **two-way `{"@path": ...}` data bindings** on `MaterialSlider`,
  `MaterialChips`, and `MaterialTabs` with `formatString` labels, and `to_message_dicts`
  serialization preserving `updateDataModel` `"value": null` key deletions.
- **Official `a2ui-adk` + `a2ui-a2a` integration (`deploy_agent.py`)** using `A2uiProcessorStore`,
  `SendA2uiToClientToolset`, `A2uiInstruction`, `A2uiEventConverter` (wrapped with macro lowering
  via `MacroLoweringEventConverter`), `A2aAgentExecutor`, `get_a2ui_agent_extension`,
  `renderer_capabilities_from_message` / `read_renderer_capabilities`, `resolve_catalogs`, and
  `validate_payload` / per-session `RendererState`.
- **Express DSL inference (`ExpressFormatFactory`)** via `A2uiRequestProcessor` with a pruned
  inference catalog (`ComponentPruningTransformer`, cutting prompt size by ~68% while keeping full
  unpruned catalog validation) and optional async live Gemini generation (`client.aio` with explicit
  `HttpOptions(timeout=...)`, clean `aclose()`, and max 1 fallback on HTTP `404` only).
- **Interactive DOM-safe local preview & inspector (`interactive_demo.py`)** that renders the
  lowered composite catalog primitives (`Visual Preview` tab) with a live client-side data model and
  emitted v1.0 `action` log, alongside `Component List`, `Express DSL`, `1-Node Macro JSON`, and
  `Expanded v1.0 Wire JSON` views.

> **Note on rendering:** The bundled `interactive_demo.py` UI includes a **lightweight DOM-safe
> preview** (`createElement` / `textContent` / `addEventListener`) of the composite catalog
> primitives used by these macros so you can interact with two-way `@path` bindings locally. Full
> native Angular Material rendering requires a compliant A2UI v1.0 host implementing the composite
> catalog (such as Gemini Enterprise).

> **Note on A2A serving & live toggle:** `deploy_agent.build_a2a_executor()` wires the
> `MacroLoweringEventConverter` onto `A2aAgentExecutor` and leaves per-turn `A2uiProcessorStore`
> population (e.g., subclassing `_prepare_session` with `try_activate_a2ui_extension` and
> `configure_session_a2ui_processor`) and HTTP serving to the host runtime. In the standalone local
> preview (`interactive_demo.py`), enabling the opt-in live Gemini checkbox calls Gemini Express DSL
> directly via `deploy_agent.generate_macro_with_gemini()` rather than routing through ADK.

> **Note on the `v1_0` catalog URI:** `config/agent_card.json` and `a2ui_macros.py` advertise
> `https://www.gstatic.com/vertexaisearch/a2ui/v1_0/gemini_enterprise_composite_catalog.json` inside
> `supportedCatalogIds`. Because that `v1_0` URL is not yet publicly hosted on `gstatic.com`
> (currently returning HTTP `404` while `v0_9` is live), this sample loads the full 52-component
> schema from the bundled local `gemini_enterprise_composite_catalog.json` file.

## Prerequisites

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/) (recommended; matches repository CI) or `pip`
- Optional: `GEMINI_API_KEY` if you opt in to live Express DSL generation in the UI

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

## Running the Sample

### 1. Run Automated Tests (Hermetic, Offline by Default)

```bash
uv run --with pytest pytest
```

Default tests run offline with `use_live_gemini=False` and strip live credential environment
variables so no paid API calls are made. Live API smoke tests (if added) use the `-m live` marker.

### 2. Inspect the Deployment Spec & A2A AgentCard (`--dry_run`)

```bash
uv run python deploy_agent.py --dry_run
```

### 3. Launch the Local Visual Preview & Wire Inspector

```bash
uv run python interactive_demo.py
```

Open `http://127.0.0.1:8895`. Try dragging the budget slider in **MMM Optimizer** (or inside the
**6-Tab Studio**'s _Optimize & MMM_ tab) or clicking platform chips in **Trend Deep-Dive** to watch
two-way `@path` bindings, `formatString` labels, and the emitted v1.0 `action` log update live.

Security defaults:

- Binds `127.0.0.1` only (pass `--host` explicitly to bind another interface).
- Same-origin responses only (no wildcard CORS header).
- Request bodies capped at 1 MiB (`413`, with `close_connection = True`).
- `use_live_gemini` defaults to `false` (enable via the opt-in checkbox when `GEMINI_API_KEY` is
  set; fallback is capped at 1 secondary model on HTTP `404` only).

## Project Files

- `a2ui_macros.py` — Typed `ComponentBuilderNode` subclasses, 10 fixture-free `@macro` definitions
  with two-way `@path` bindings and nested composition, and `MacroExpander` + `to_message_dicts`
  lowering helpers.
- `deploy_agent.py` — Official `a2ui-adk` / `a2ui-a2a` integration (`A2uiProcessorStore`,
  `SendA2uiToClientToolset`, `A2uiInstruction`, `MacroLoweringEventConverter`, `A2aAgentExecutor`),
  `ExpressFormatFactory` request processor, per-turn capability negotiation, `validate_payload` /
  `RendererState` checks, async live Gemini helper, and `get_a2ui_agent_extension` AgentCard.
- `interactive_demo.py` — Demo fixture presets, per-session `RendererState` tracker, and DOM-safe
  local preview + Express DSL / wire inspector server.
- `test_pipeline.py` — Hermetic pytest suite covering macros, two-way `@path` bindings,
  `updateDataModel` null deletions, incremental non-root updates, `a2ui-adk` / `a2ui-a2a` event
  conversion, Express DSL Gemini helper, and loopback HTTP security controls.
- `config/agent_card.json` — A2A AgentCard metadata using v1.0 `supportedCatalogIds`.
- `gemini_enterprise_composite_catalog.json` — Bundled local A2UI v1.0 composite catalog schema.
- `skills/campaign-studio-a2ui/SKILL.md` — Agent skill instructions using v1.0 metadata keys.
