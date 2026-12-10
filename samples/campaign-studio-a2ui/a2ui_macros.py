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

"""Campaign Studio & Creative Asset Studio macros built on `a2ui.transformers.macros`.

All 10 macros are pure, fixture-free templates built on the official A2UI v1.0
`MacroExpander` and typed `ComponentBuilderNode` subclasses for the bundled
Gemini Enterprise composite catalog (`gemini_enterprise_composite_catalog.json`).
Interactive controls (`MaterialSlider`, `MaterialChips`, `MaterialTabs`) use
two-way `{"@path": ...}` data bindings so renderer edits sync with the data model
and flow directly into action contexts.

Note on catalog URI: `COMPOSITE_CATALOG_ID` follows the Gemini Enterprise v1.0
catalog identifier convention. Because the hosted `v1_0` URL on `gstatic.com` is
not yet publicly published, this sample loads the full JSON Schema from the
bundled local `gemini_enterprise_composite_catalog.json` file.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import functools
import json
from pathlib import Path
from typing import Any, Literal, Optional

from a2ui.builder.v1_0 import (
    Action,
    ActionEvent,
    Child,
    ChildList,
    ComponentBuilderNode,
    DataBinding,
    DynamicBoolean,
    DynamicNumber,
    DynamicString,
    DynamicValue,
    FunctionCall,
)
from a2ui.core import A2uiValidationError, Catalog, CatalogApi
from a2ui.core.schema import AgentToRendererMessage
from a2ui.parser import to_message_dicts
from a2ui.processor import CatalogConfig
from a2ui.transformers.macros import MacroExpander, macro
from pydantic import BaseModel, TypeAdapter

A2UI_PROTOCOL_VERSION = "1.0"
COMPOSITE_CATALOG_ID = (
    "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/"
    "gemini_enterprise_composite_catalog.json"
)
CATALOG_PATH = (
    Path(__file__).resolve().parent / "gemini_enterprise_composite_catalog.json"
)

_MESSAGE_ADAPTER: TypeAdapter[AgentToRendererMessage] = TypeAdapter(
    AgentToRendererMessage
)
_COMPONENT_ENVELOPE_KEYS = frozenset({"createSurface", "updateComponents"})


# ---------------------------------------------------------------------------
# Typed builder nodes for the bundled Gemini Enterprise v1.0 composite catalog
# ---------------------------------------------------------------------------


class GeminiEnterpriseNode(ComponentBuilderNode, catalog_id=COMPOSITE_CATALOG_ID):
    """Base builder node stamped with the bundled composite catalog ID."""


class SelectOption(BaseModel):
    """Option item for `MaterialChips`."""

    label: DynamicString
    value: str


class MaterialTabEntry(BaseModel):
    """Tab entry pairing a label with a child content component."""

    label: DynamicString
    content: Child


class TableColumn(BaseModel):
    """Column specification for `MaterialTable`."""

    header: str
    field: str


class MaterialText(GeminiEnterpriseNode):
    component: Literal["MaterialText"] = "MaterialText"
    text: DynamicString
    usageHint: Optional[
        Literal[
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "caption",
            "body",
            "subtitle1",
            "subtitle2",
            "body1",
            "body2",
        ]
    ] = None


class MaterialButton(GeminiEnterpriseNode):
    component: Literal["MaterialButton"] = "MaterialButton"
    label: Optional[DynamicString] = None
    leadingIcon: Optional[DynamicString] = None
    trailingIcon: Optional[DynamicString] = None
    color: Optional[DynamicString] = None
    variant: Optional[DynamicString] = None
    action: Optional[Action] = None
    tooltip: Optional[DynamicString] = None


class MaterialCard(GeminiEnterpriseNode):
    component: Literal["MaterialCard"] = "MaterialCard"
    children: ChildList
    appearance: Optional[Literal["outlined", "raised"]] = None
    align: Optional[Literal["center", "end", "start", "stretch"]] = None


class MaterialColumn(GeminiEnterpriseNode):
    component: Literal["MaterialColumn"] = "MaterialColumn"
    children: ChildList
    justify: Optional[
        Literal[
            "start",
            "center",
            "end",
            "spaceBetween",
            "spaceAround",
            "spaceEvenly",
        ]
    ] = None
    align: Optional[Literal["center", "end", "start", "stretch"]] = None


class MaterialRow(GeminiEnterpriseNode):
    component: Literal["MaterialRow"] = "MaterialRow"
    children: ChildList
    justify: Optional[
        Literal[
            "center",
            "end",
            "spaceAround",
            "spaceBetween",
            "spaceEvenly",
            "start",
        ]
    ] = None
    align: Optional[Literal["start", "center", "end", "stretch"]] = None


class MaterialChips(GeminiEnterpriseNode):
    component: Literal["MaterialChips"] = "MaterialChips"
    options: list[SelectOption]
    value: Optional[DynamicString] = None
    action: Optional[Action] = None


class MaterialTabs(GeminiEnterpriseNode):
    component: Literal["MaterialTabs"] = "MaterialTabs"
    tabs: list[MaterialTabEntry]
    activeTab: Optional[DynamicNumber] = None


class MaterialTable(GeminiEnterpriseNode):
    component: Literal["MaterialTable"] = "MaterialTable"
    columns: list[TableColumn]
    rows: list[dict[str, str]]
    caption: Optional[DynamicString] = None


class MaterialImage(GeminiEnterpriseNode):
    component: Literal["MaterialImage"] = "MaterialImage"
    url: DynamicString
    alt: Optional[DynamicString] = None
    fit: Optional[Literal["fill", "contain", "cover", "scaleDown", "none"]] = None
    aspectRatio: Optional[DynamicString] = None
    roundedCorners: Optional[DynamicBoolean] = None


class MaterialDivider(GeminiEnterpriseNode):
    component: Literal["MaterialDivider"] = "MaterialDivider"
    inset: Optional[DynamicBoolean] = None


class MaterialProgressBar(GeminiEnterpriseNode):
    component: Literal["MaterialProgressBar"] = "MaterialProgressBar"
    value: Optional[DynamicNumber] = None
    mode: Optional[DynamicString] = None
    color: Optional[DynamicString] = None


class MaterialSlider(GeminiEnterpriseNode):
    component: Literal["MaterialSlider"] = "MaterialSlider"
    value: Optional[DynamicNumber] = None
    min: Optional[DynamicNumber] = None
    max: Optional[DynamicNumber] = None
    step: Optional[DynamicNumber] = None
    ariaLabel: Optional[DynamicString] = None


class MaterialExpansionPanel(GeminiEnterpriseNode):
    component: Literal["MaterialExpansionPanel"] = "MaterialExpansionPanel"
    title: DynamicString
    children: ChildList
    description: Optional[DynamicString] = None
    expanded: Optional[DynamicBoolean] = None


class VegaChart(GeminiEnterpriseNode):
    component: Literal["VegaChart"] = "VegaChart"
    spec: DynamicValue
    height: Optional[DynamicNumber] = None


def bind(path: str) -> DataBinding:
    """Creates a v1.0 `{"@path": ...}` JSON Pointer binding."""
    normalized = path.strip()
    if not normalized.startswith("/"):
        raise A2uiValidationError(
            f"Data binding path must start with '/', got {path!r}."
        )
    return DataBinding(path=normalized)


def formatted(template: str) -> dict[str, Any]:
    """Builds a v1.0 `formatString` function call interpolating `${/path}` values."""
    return {"@call": "formatString", "args": {"value": template}}


def _event(
    name: str,
    context: Optional[dict[str, Any]] = None,
    user_message: Optional[DynamicString] = None,
) -> Action:
    """Creates an A2UI v1.0 event action without stringifying dynamic bindings."""
    kwargs: dict[str, Any] = {"name": name}
    if context is not None:
        kwargs["context"] = context
    if user_message is not None:
        kwargs["userMessage"] = user_message
    return Action(event=ActionEvent(**kwargs))


# ---------------------------------------------------------------------------
# Declarative macro parameter sub-models (no demo fixture defaults)
# ---------------------------------------------------------------------------


class TrendItem(BaseModel):
    """Summary row for a breakout trend."""

    id: str
    title: str
    category: str = ""
    region: str = ""
    growth: str = ""
    summary: str = ""


class VideoItem(BaseModel):
    """Representative curated video reference."""

    title: str
    channel: str
    views: str
    url: Optional[str] = None


class SourceItem(BaseModel):
    """Grounded bibliography source."""

    publisher: str
    title: str
    url: str


class SocialPostItem(BaseModel):
    """Ranked social media post row."""

    creator: str
    platform: str
    caption: str
    views: str
    sentiment: str = ""


class VariantItem(BaseModel):
    """Aspect-ratio ad creative variant."""

    name: str
    ratio: str
    dimensions: str
    status: str = "Pending"
    notes: str = ""


class ComplianceCheckItem(BaseModel):
    """Single check in a brand, legal, or quality compliance audit."""

    dimension: str
    category: str = "Brand"
    status: str = "Pending"
    finding: str = ""
    remediation: str = ""


class MmmChannelItem(BaseModel):
    """Marketing Mix Modeling channel allocation row."""

    channel: str
    current_pct: int
    recommended_pct: int
    current_roas: str
    projected_roas: str


# ---------------------------------------------------------------------------
# Official A2UI v1.0 `@macro` definitions (pure templates, two-way `@path`)
# ---------------------------------------------------------------------------


@macro
def TrendInsightCard(
    trend_id: str,
    trend_name: DynamicString,
    category: DynamicString = "",
    growth_badge: DynamicString = "",
    summary: DynamicString = "",
) -> MaterialCard:
    """Compact summary card for one cultural or market trend.

    Args:
        trend_id: Stable identifier emitted in the `click_trend` action context.
        trend_name: Display title or data binding for the trend.
        category: Category label (e.g. Collectibles, Beverage, Tech).
        growth_badge: Relative growth indicator badge.
        summary: Short 1-2 sentence trend explanation.
    """
    return MaterialCard(
        appearance="outlined",
        children=[
            MaterialRow(
                justify="spaceBetween",
                align="center",
                children=[
                    MaterialText(text=trend_name, usageHint="h4"),
                    MaterialText(text=growth_badge, usageHint="caption"),
                ],
            ),
            MaterialText(text=category, usageHint="subtitle2"),
            MaterialText(text=summary, usageHint="body2"),
            MaterialButton(
                label="Explore trend",
                variant="stroked",
                color="primary",
                action=_event(
                    "click_trend",
                    {"trend_id": trend_id, "trend_name": trend_name},
                ),
            ),
        ],
    )


@macro
def TrendExplanationCanvas(
    trend_name: DynamicString,
    summary: DynamicString,
    key_identifiers: DynamicString,
    user_participation: DynamicString,
    audience_profile: DynamicString,
    timeline: DynamicString,
    growth_badge: DynamicString = "",
    tab_path: str = "/trend/active_tab",
    platform_path: str = "/trend/platform",
    top_videos: Optional[Sequence[VideoItem]] = None,
    sources: Optional[Sequence[SourceItem]] = None,
    social_posts: Optional[Sequence[SocialPostItem]] = None,
    velocity_points: Optional[Sequence[int]] = None,
) -> MaterialColumn:
    """Trend discovery and deep-dive analysis surface with two-way tab/filter bindings.

    Args:
        trend_name: Trend title or `{"@path": ...}` binding preserved in actions.
        summary: Executive summary of the trend.
        key_identifiers: Core hashtags, products, and audio/visual cues.
        user_participation: How creators and audiences participate.
        audience_profile: Demographics and communities driving growth.
        timeline: Key milestones from emergence to peak velocity.
        growth_badge: Growth delta label shown in the header.
        tab_path: Data-model JSON Pointer bound two-way to `MaterialTabs.activeTab`.
        platform_path: Data-model JSON Pointer bound two-way to `MaterialChips.value`
            and forwarded in `selectPlatformFilter`.
        top_videos: Representative curated video references.
        sources: Grounded publisher citations.
        social_posts: Ranked social posts table rows.
        velocity_points: Trailing relative engagement scores (0-100).
    """
    videos = list(top_videos or [])
    citations = list(sources or [])
    posts = list(social_posts or [])
    series = list(velocity_points or [])
    tab_binding = bind(tab_path)
    platform_binding = bind(platform_path)

    video_cards: list[ComponentBuilderNode] = []
    for video in videos[:4]:
        card_children: list[ComponentBuilderNode] = [
            MaterialText(text=video.title, usageHint="subtitle1"),
            MaterialText(
                text=f"{video.channel} · {video.views}",
                usageHint="caption",
            ),
        ]
        if video.url:
            card_children.append(
                MaterialButton(
                    label="Open video",
                    variant="basic",
                    action=Action(
                        function_call=FunctionCall(
                            call="openUrl", args={"url": video.url}
                        )
                    ),
                )
            )
        video_cards.append(MaterialCard(appearance="outlined", children=card_children))

    source_rows = [
        {"publisher": src.publisher, "title": src.title, "url": src.url}
        for src in citations
    ]
    post_rows = [
        {
            "creator": post.creator,
            "platform": post.platform,
            "caption": post.caption,
            "views": post.views,
            "sentiment": post.sentiment,
        }
        for post in posts
    ]

    overview_children: list[ComponentBuilderNode] = [
        MaterialCard(
            appearance="raised",
            children=[
                MaterialText(text="Executive Summary", usageHint="h4"),
                MaterialText(text=summary, usageHint="body1"),
            ],
        ),
        MaterialRow(
            children=[
                MaterialCard(
                    appearance="outlined",
                    children=[
                        MaterialText(text="Key Identifiers", usageHint="subtitle1"),
                        MaterialText(text=key_identifiers, usageHint="body2"),
                    ],
                ),
                MaterialCard(
                    appearance="outlined",
                    children=[
                        MaterialText(text="User Participation", usageHint="subtitle1"),
                        MaterialText(text=user_participation, usageHint="body2"),
                    ],
                ),
            ]
        ),
        MaterialRow(
            children=[
                MaterialCard(
                    appearance="outlined",
                    children=[
                        MaterialText(text="Audience Profile", usageHint="subtitle1"),
                        MaterialText(text=audience_profile, usageHint="body2"),
                    ],
                ),
                MaterialCard(
                    appearance="outlined",
                    children=[
                        MaterialText(text="Timeline", usageHint="subtitle1"),
                        MaterialText(text=timeline, usageHint="body2"),
                    ],
                ),
            ]
        ),
    ]
    if video_cards:
        overview_children.append(
            MaterialColumn(
                children=[
                    MaterialText(text="Top Curated Videos", usageHint="h4"),
                    MaterialRow(children=video_cards),
                ]
            )
        )
    if source_rows:
        overview_children.append(
            MaterialExpansionPanel(
                title=f"Grounded Sources ({len(source_rows)})",
                expanded=False,
                children=[
                    MaterialTable(
                        caption="Publisher citations",
                        columns=[
                            TableColumn(header="Publisher", field="publisher"),
                            TableColumn(header="Title", field="title"),
                            TableColumn(header="URL", field="url"),
                        ],
                        rows=source_rows,
                    )
                ],
            )
        )

    velocity_block: ComponentBuilderNode
    if series:
        vega_values = [
            {
                "day": f"D-{len(series) - idx}",
                "score": score,
                "window": (
                    "Processing" if idx >= max(0, len(series) - 3) else "Verified"
                ),
            }
            for idx, score in enumerate(series)
        ]
        velocity_block = VegaChart(
            height=220,
            spec={
                "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
                "mark": {"type": "line", "point": True},
                "data": {"values": vega_values},
                "encoding": {
                    "x": {"field": "day", "type": "ordinal", "title": "Day"},
                    "y": {
                        "field": "score",
                        "type": "quantitative",
                        "title": "Relative Interest",
                        "scale": {"domain": [0, 100]},
                    },
                    "color": {"field": "window", "type": "nominal"},
                },
            },
        )
    else:
        velocity_block = MaterialText(
            text="No engagement velocity points provided yet.", usageHint="body2"
        )

    social_block: ComponentBuilderNode
    if post_rows:
        social_block = MaterialTable(
            caption="Ranked social video posts",
            columns=[
                TableColumn(header="Creator", field="creator"),
                TableColumn(header="Platform", field="platform"),
                TableColumn(header="Caption", field="caption"),
                TableColumn(header="Views", field="views"),
                TableColumn(header="Sentiment", field="sentiment"),
            ],
            rows=post_rows,
        )
    else:
        social_block = MaterialText(
            text="No social video posts provided yet.", usageHint="body2"
        )

    engagement_children: list[ComponentBuilderNode] = [
        MaterialCard(
            appearance="outlined",
            children=[
                MaterialText(
                    text="Engagement Velocity (Verified vs. Processing Window)",
                    usageHint="h4",
                ),
                velocity_block,
            ],
        ),
        MaterialChips(
            value=platform_binding,
            options=[
                SelectOption(label="All Platforms", value="all"),
                SelectOption(label="YouTube", value="youtube"),
                SelectOption(label="TikTok", value="tiktok"),
            ],
            action=_event(
                "selectPlatformFilter",
                {"trend_name": trend_name, "platform": platform_binding},
                user_message=formatted(
                    f"Filter social posts by ${{{platform_binding.path}}}"
                ),
            ),
        ),
        social_block,
    ]

    return MaterialColumn(
        children=[
            MaterialRow(
                justify="spaceBetween",
                align="center",
                children=[
                    MaterialColumn(
                        children=[
                            MaterialText(text=trend_name, usageHint="h2"),
                            MaterialText(text=growth_badge, usageHint="subtitle2"),
                        ]
                    ),
                    MaterialButton(
                        label="Save to Sources",
                        variant="raised",
                        color="primary",
                        action=_event(
                            "saveTrendToSources",
                            {"trend_name": trend_name},
                        ),
                    ),
                ],
            ),
            MaterialDivider(),
            MaterialTabs(
                activeTab=tab_binding,
                tabs=[
                    MaterialTabEntry(
                        label="Overview & Grounding",
                        content=MaterialColumn(children=overview_children),
                    ),
                    MaterialTabEntry(
                        label="Engagement & Social",
                        content=MaterialColumn(children=engagement_children),
                    ),
                ],
            ),
        ]
    )


@macro
def TopTrendsBoard(
    heading: DynamicString = "Explore Breakout Trends",
    subtitle: DynamicString = "",
    trends: Optional[Sequence[TrendItem]] = None,
) -> MaterialColumn:
    """Gallery listing breakout trends with click-through actions.

    Args:
        heading: Board title.
        subtitle: Short contextual subtitle.
        trends: List of trend summary records.
    """
    items = list(trends or [])
    cards: list[ComponentBuilderNode] = [
        TrendInsightCard(
            trend_id=item.id,
            trend_name=item.title,
            category=(
                f"{item.category} · {item.region}"
                if item.category and item.region
                else (item.category or item.region)
            ),
            growth_badge=item.growth,
            summary=item.summary,
        )
        for item in items
    ]
    if not cards:
        cards.append(MaterialText(text="No trends available yet.", usageHint="body2"))
    return MaterialColumn(
        children=[
            MaterialText(text=heading, usageHint="h2"),
            MaterialText(text=subtitle, usageHint="subtitle1"),
            MaterialDivider(),
            MaterialColumn(children=cards),
        ]
    )


@macro
def CampaignOverviewBoard(
    campaign_title: DynamicString,
    plan_status: DynamicString = "Draft",
    total_budget_label: DynamicString = "TBD",
    projected_roas_label: DynamicString = "TBD",
    spotlight_trend: DynamicString = "",
    readiness_pct: DynamicNumber = 0,
) -> MaterialCard:
    """Executive overview card summarizing campaign readiness and KPIs.

    Args:
        campaign_title: Name of the campaign.
        plan_status: Current workflow status badge.
        total_budget_label: Formatted total budget label or binding.
        projected_roas_label: Expected return on ad spend or binding.
        spotlight_trend: One-line summary of the anchor trend.
        readiness_pct: Completion readiness percentage (0-100) or data binding.
    """
    return MaterialCard(
        appearance="raised",
        children=[
            MaterialRow(
                justify="spaceBetween",
                align="center",
                children=[
                    MaterialText(text=campaign_title, usageHint="h3"),
                    MaterialText(text=plan_status, usageHint="subtitle2"),
                ],
            ),
            MaterialRow(
                children=[
                    MaterialCard(
                        appearance="outlined",
                        children=[
                            MaterialText(text="Total Budget", usageHint="caption"),
                            MaterialText(text=total_budget_label, usageHint="h4"),
                        ],
                    ),
                    MaterialCard(
                        appearance="outlined",
                        children=[
                            MaterialText(text="Projected ROAS", usageHint="caption"),
                            MaterialText(text=projected_roas_label, usageHint="h4"),
                        ],
                    ),
                ]
            ),
            MaterialText(text=spotlight_trend, usageHint="body1"),
            MaterialProgressBar(
                value=readiness_pct, mode="determinate", color="primary"
            ),
        ],
    )


@macro
def PersonaInsightsCard(
    persona_name: DynamicString,
    audience_share: DynamicString,
    channels: DynamicString,
    motivation: DynamicString,
    creative_hook: DynamicString,
) -> MaterialCard:
    """Target audience persona summary card.

    Args:
        persona_name: Segment label.
        audience_share: Percentage share of target audience.
        channels: Primary media channels.
        motivation: Key purchase or engagement driver.
        creative_hook: Recommended messaging hook.
    """
    return MaterialCard(
        appearance="outlined",
        children=[
            MaterialRow(
                justify="spaceBetween",
                align="center",
                children=[
                    MaterialText(text=persona_name, usageHint="h4"),
                    MaterialText(text=audience_share, usageHint="caption"),
                ],
            ),
            MaterialText(text=channels, usageHint="subtitle2"),
            MaterialText(text=motivation, usageHint="body2"),
            MaterialText(text=creative_hook, usageHint="body1"),
            MaterialButton(
                label="Prioritize persona",
                variant="stroked",
                action=_event("selectPersona", {"persona_name": persona_name}),
            ),
        ],
    )


@macro
def CreativeBriefCard(
    brief_title: DynamicString,
    objective: DynamicString,
    core_message: DynamicString,
    kpis: DynamicString,
    deliverables: DynamicString,
) -> MaterialCard:
    """Master campaign brief card with approval action.

    Args:
        brief_title: Brief title.
        objective: Primary business/marketing objective.
        core_message: Core proposition.
        kpis: Target measurement metrics.
        deliverables: Required asset list.
    """
    return MaterialCard(
        appearance="outlined",
        children=[
            MaterialText(text=brief_title, usageHint="h3"),
            MaterialDivider(),
            MaterialText(text=objective, usageHint="body1"),
            MaterialText(text=core_message, usageHint="body2"),
            MaterialText(text=kpis, usageHint="caption"),
            MaterialText(text=deliverables, usageHint="caption"),
            MaterialButton(
                label="Approve brief",
                variant="raised",
                color="primary",
                action=_event("approveBrief", {"brief_title": brief_title}),
            ),
        ],
    )


@macro
def AssetApprovalCard(
    asset_title: DynamicString,
    ad_format: DynamicString,
    compliance_status: DynamicString,
    preview_url: DynamicString,
    notes: DynamicString = "",
) -> MaterialCard:
    """Creative asset preview card with approve/remix actions.

    Args:
        asset_title: Asset or variant name.
        ad_format: Channel format (e.g. Demand Gen 1.91:1).
        compliance_status: Current brand/legal review status.
        preview_url: Image URL or binding for preview rendering.
        notes: Reviewer feedback notes.
    """
    return MaterialCard(
        appearance="outlined",
        children=[
            MaterialImage(
                url=preview_url,
                alt=asset_title,
                fit="cover",
                roundedCorners=True,
            ),
            MaterialText(text=asset_title, usageHint="h4"),
            MaterialText(text=ad_format, usageHint="subtitle2"),
            MaterialText(text=compliance_status, usageHint="caption"),
            MaterialText(text=notes, usageHint="body2"),
            MaterialRow(
                children=[
                    MaterialButton(
                        label="Approve asset",
                        variant="raised",
                        color="primary",
                        action=_event(
                            "approveCreativeAsset", {"asset_title": asset_title}
                        ),
                    ),
                    MaterialButton(
                        label="Request remix",
                        variant="stroked",
                        action=_event(
                            "generateBrandSafeRemix", {"asset_title": asset_title}
                        ),
                    ),
                ]
            ),
        ],
    )


@macro
def CampaignOptimizationPanel(
    heading: DynamicString = "Marketing Mix Modeling (MMM) Optimization",
    budget_path: str = "/mmm/total_budget_k",
    min_budget_k: int = 100,
    max_budget_k: int = 2000,
    step_k: int = 25,
    channels: Optional[Sequence[MmmChannelItem]] = None,
) -> MaterialCard:
    """Interactive budget slider and channel ROAS panel with two-way `@path` binding.

    Dragging the slider updates `budget_path` in the renderer data model, which
    re-evaluates the formatted heading label and sends the updated value in the
    `applyMmmOptimization` action context.

    Args:
        heading: Panel title.
        budget_path: Data-model JSON Pointer bound two-way to slider, label, and action.
        min_budget_k: Minimum slider budget (thousands of USD).
        max_budget_k: Maximum slider budget (thousands of USD).
        step_k: Slider increment step (thousands of USD).
        channels: Channel-level allocation and ROAS projections.
    """
    budget_binding = bind(budget_path)
    rows = list(channels or [])
    table_or_empty: ComponentBuilderNode
    if rows:
        table_or_empty = MaterialTable(
            caption="Channel allocation and projected ROAS",
            columns=[
                TableColumn(header="Channel", field="channel"),
                TableColumn(header="Current %", field="current_pct"),
                TableColumn(header="Recommended %", field="recommended_pct"),
                TableColumn(header="Current ROAS", field="current_roas"),
                TableColumn(header="Projected ROAS", field="projected_roas"),
            ],
            rows=[
                {
                    "channel": item.channel,
                    "current_pct": f"{item.current_pct}%",
                    "recommended_pct": f"{item.recommended_pct}%",
                    "current_roas": item.current_roas,
                    "projected_roas": item.projected_roas,
                }
                for item in rows
            ],
        )
    else:
        table_or_empty = MaterialText(
            text="No channel allocation rows provided yet.", usageHint="body2"
        )

    return MaterialCard(
        appearance="outlined",
        children=[
            MaterialText(text=heading, usageHint="h3"),
            MaterialText(
                text=formatted(f"Total Budget Scenario: $${{{budget_binding.path}}}K"),
                usageHint="subtitle2",
            ),
            MaterialSlider(
                value=budget_binding,
                min=min_budget_k,
                max=max_budget_k,
                step=step_k,
                ariaLabel="Total campaign budget in thousands",
            ),
            table_or_empty,
            MaterialButton(
                label="Apply recommended mix",
                variant="raised",
                color="primary",
                action=_event(
                    "applyMmmOptimization",
                    {"total_budget_k": budget_binding},
                    user_message=formatted(
                        f"Apply recommended mix at $${{{budget_binding.path}}}K"
                    ),
                ),
            ),
        ],
    )


@macro
def CampaignStudioShell(
    campaign_title: DynamicString,
    campaign_subtitle: DynamicString = "",
    plan_status: DynamicString = "Draft",
    tab_path: str = "/studio/active_tab",
    budget_path: str = "/mmm/total_budget_k",
    projected_roas_label: DynamicString = "TBD",
    readiness_pct: DynamicNumber = 0,
    spotlight_trend_id: str = "anchor-trend",
    spotlight_trend_name: DynamicString = "No anchor trend selected",
    spotlight_trend_growth: DynamicString = "",
    spotlight_trend_summary: DynamicString = "",
    persona_name: DynamicString = "Primary Audience",
    persona_share: DynamicString = "",
    persona_channels: DynamicString = "",
    persona_motivation: DynamicString = "",
    persona_hook: DynamicString = "",
    brief_objective: DynamicString = "",
    brief_message: DynamicString = "",
    brief_kpis: DynamicString = "",
    brief_deliverables: DynamicString = "",
    featured_asset_title: DynamicString = "Hero Variant",
    featured_asset_format: DynamicString = "",
    featured_asset_status: DynamicString = "Pending",
    featured_asset_url: DynamicString = "",
    featured_asset_notes: DynamicString = "",
    mmm_channels: Optional[Sequence[MmmChannelItem]] = None,
) -> MaterialColumn:
    """Six-tab Campaign Studio workspace composing the stage macros directly.

    Demonstrates nested macro composition by reusing `CampaignOverviewBoard`,
    `TrendInsightCard`, `PersonaInsightsCard`, `CreativeBriefCard`,
    `AssetApprovalCard`, and `CampaignOptimizationPanel` with shared `@path`
    data bindings instead of duplicating stage UI.

    Args:
        campaign_title: Campaign heading.
        campaign_subtitle: Supporting sub-heading.
        plan_status: Status label.
        tab_path: Data-model JSON Pointer bound two-way to `MaterialTabs.activeTab`.
        budget_path: Data-model JSON Pointer shared by overview KPI and MMM slider.
        projected_roas_label: Expected return on ad spend label.
        readiness_pct: Campaign readiness progress (0-100) or data binding.
        spotlight_trend_id: Identifier for the anchor trend card action.
        spotlight_trend_name: Anchor trend display name.
        spotlight_trend_growth: Anchor trend growth indicator.
        spotlight_trend_summary: Anchor trend short summary.
        persona_name: Primary audience segment name.
        persona_share: Primary audience share label.
        persona_channels: Primary media channels.
        persona_motivation: Key purchase or engagement driver.
        persona_hook: Recommended messaging hook.
        brief_objective: Campaign brief objective.
        brief_message: Core campaign proposition.
        brief_kpis: Target KPI summary.
        brief_deliverables: Required deliverable list.
        featured_asset_title: Featured asset title for approval tab.
        featured_asset_format: Featured asset channel format.
        featured_asset_status: Current review status.
        featured_asset_url: Optional preview image URL for the featured asset.
        featured_asset_notes: Reviewer notes on the featured asset.
        mmm_channels: Channel allocation rows passed into `CampaignOptimizationPanel`.
    """
    tab_binding = bind(tab_path)
    budget_binding = bind(budget_path)
    budget_label = formatted(f"$${{{budget_binding.path}}}K")
    asset_tab_content: ComponentBuilderNode
    if featured_asset_url:
        asset_tab_content = AssetApprovalCard(
            asset_title=featured_asset_title,
            ad_format=featured_asset_format,
            compliance_status=featured_asset_status,
            preview_url=featured_asset_url,
            notes=featured_asset_notes,
        )
    else:
        asset_tab_content = MaterialCard(
            appearance="outlined",
            children=[
                MaterialText(text="Creative Queue", usageHint="h4"),
                MaterialText(
                    text=featured_asset_notes or "No creative assets queued yet.",
                    usageHint="body2",
                ),
            ],
        )

    return MaterialColumn(
        children=[
            MaterialRow(
                justify="spaceBetween",
                align="center",
                children=[
                    MaterialColumn(
                        children=[
                            MaterialText(text=campaign_title, usageHint="h2"),
                            MaterialText(text=campaign_subtitle, usageHint="subtitle1"),
                        ]
                    ),
                    MaterialText(text=plan_status, usageHint="caption"),
                ],
            ),
            MaterialDivider(),
            MaterialTabs(
                activeTab=tab_binding,
                tabs=[
                    MaterialTabEntry(
                        label="Overview",
                        content=CampaignOverviewBoard(
                            campaign_title=campaign_title,
                            plan_status=plan_status,
                            total_budget_label=budget_label,
                            projected_roas_label=projected_roas_label,
                            spotlight_trend=spotlight_trend_name,
                            readiness_pct=readiness_pct,
                        ),
                    ),
                    MaterialTabEntry(
                        label="Explore Trends",
                        content=TrendInsightCard(
                            trend_id=spotlight_trend_id,
                            trend_name=spotlight_trend_name,
                            growth_badge=spotlight_trend_growth,
                            summary=spotlight_trend_summary,
                        ),
                    ),
                    MaterialTabEntry(
                        label="Personas",
                        content=PersonaInsightsCard(
                            persona_name=persona_name,
                            audience_share=persona_share,
                            channels=persona_channels,
                            motivation=persona_motivation,
                            creative_hook=persona_hook,
                        ),
                    ),
                    MaterialTabEntry(
                        label="Campaign Brief",
                        content=CreativeBriefCard(
                            brief_title=campaign_title,
                            objective=brief_objective,
                            core_message=brief_message,
                            kpis=brief_kpis,
                            deliverables=brief_deliverables,
                        ),
                    ),
                    MaterialTabEntry(
                        label="Assets & Approvals",
                        content=asset_tab_content,
                    ),
                    MaterialTabEntry(
                        label="Optimize & MMM",
                        content=CampaignOptimizationPanel(
                            budget_path=budget_path,
                            channels=mmm_channels,
                        ),
                    ),
                ],
            ),
        ]
    )


@macro
def AssetStudioCanvas(
    campaign_name: DynamicString,
    headline: DynamicString,
    description: DynamicString,
    ad_format: DynamicString = "",
    brand_guideline: DynamicString = "",
    language: DynamicString = "",
    compliance_summary: DynamicString = "Pending review",
    version_number: int = 1,
    tab_path: str = "/asset_studio/active_tab",
    variants: Optional[Sequence[VariantItem]] = None,
    compliance_checks: Optional[Sequence[ComplianceCheckItem]] = None,
) -> MaterialColumn:
    """Creative Asset Studio and brand/legal compliance review surface.

    Args:
        campaign_name: Campaign title or dynamic binding.
        headline: Primary ad headline.
        description: Primary ad body copy.
        ad_format: Target ad format label.
        brand_guideline: Active brand guidelines profile.
        language: Target localization language.
        compliance_summary: Summary count of compliance check severities.
        version_number: Creative revision number (v1, v2, ...).
        tab_path: Data-model JSON Pointer bound two-way to `MaterialTabs.activeTab`.
        variants: Multi-aspect-ratio variant specifications.
        compliance_checks: Brand, legal, and quality compliance audit items.
    """
    variant_list = list(variants or [])
    checks = list(compliance_checks or [])
    tab_binding = bind(tab_path)

    variants_content: ComponentBuilderNode
    if variant_list:
        variants_content = MaterialTable(
            caption="Generated multi-ratio variants",
            columns=[
                TableColumn(header="Variant", field="name"),
                TableColumn(header="Ratio", field="ratio"),
                TableColumn(header="Dimensions", field="dimensions"),
                TableColumn(header="Status", field="status"),
                TableColumn(header="Notes", field="notes"),
            ],
            rows=[
                {
                    "name": item.name,
                    "ratio": item.ratio,
                    "dimensions": item.dimensions,
                    "status": item.status,
                    "notes": item.notes,
                }
                for item in variant_list
            ],
        )
    else:
        variants_content = MaterialText(
            text="No aspect-ratio variants generated yet.", usageHint="body2"
        )

    checks_content: ComponentBuilderNode
    if checks:
        checks_content = MaterialTable(
            caption="Brand, legal, and quality compliance audit",
            columns=[
                TableColumn(header="Dimension", field="dimension"),
                TableColumn(header="Category", field="category"),
                TableColumn(header="Status", field="status"),
                TableColumn(header="Finding", field="finding"),
                TableColumn(header="Remediation", field="remediation"),
            ],
            rows=[
                {
                    "dimension": chk.dimension,
                    "category": chk.category,
                    "status": chk.status,
                    "finding": chk.finding,
                    "remediation": chk.remediation,
                }
                for chk in checks
            ],
        )
    else:
        checks_content = MaterialText(
            text="No compliance checks run yet.", usageHint="body2"
        )

    return MaterialColumn(
        children=[
            MaterialRow(
                justify="spaceBetween",
                align="center",
                children=[
                    MaterialColumn(
                        children=[
                            MaterialText(text=campaign_name, usageHint="h2"),
                            MaterialText(text=ad_format, usageHint="subtitle2"),
                        ]
                    ),
                    MaterialButton(
                        label=f"Generate v{version_number + 1} Brand-Safe Remix",
                        variant="raised",
                        color="primary",
                        action=_event(
                            "generateBrandSafeRemix",
                            {
                                "campaign_name": campaign_name,
                                "headline": headline,
                                "version_number": version_number,
                            },
                        ),
                    ),
                ],
            ),
            MaterialCard(
                appearance="raised",
                children=[
                    MaterialText(text=headline, usageHint="h3"),
                    MaterialText(text=description, usageHint="body1"),
                    MaterialRow(
                        justify="spaceBetween",
                        children=[
                            MaterialText(text=brand_guideline, usageHint="caption"),
                            MaterialText(text=language, usageHint="caption"),
                            MaterialText(text=compliance_summary, usageHint="caption"),
                        ],
                    ),
                ],
            ),
            MaterialTabs(
                activeTab=tab_binding,
                tabs=[
                    MaterialTabEntry(
                        label="Aspect-Ratio Variants",
                        content=variants_content,
                    ),
                    MaterialTabEntry(
                        label="Compliance Audit",
                        content=checks_content,
                    ),
                    MaterialTabEntry(
                        label="Brand Standards & Quality Guidance",
                        content=MaterialCard(
                            appearance="outlined",
                            children=[
                                MaterialText(
                                    text="Brand Standards & Quality Guidance",
                                    usageHint="h4",
                                ),
                                MaterialText(
                                    text=(
                                        "Verify claim substantiation, preserve platform"
                                        " safe zones, ensure localized tone accuracy,"
                                        " and confirm visual contrast before launch"
                                        " approval."
                                    ),
                                    usageHint="body2",
                                ),
                                MaterialButton(
                                    label="Copy compliance summary",
                                    variant="stroked",
                                    action=_event(
                                        "copyAllCompliance",
                                        {"campaign_name": campaign_name},
                                    ),
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        ]
    )


CAMPAIGN_STUDIO_MACROS = (
    TrendInsightCard,
    TrendExplanationCanvas,
    TopTrendsBoard,
    CampaignOverviewBoard,
    PersonaInsightsCard,
    CreativeBriefCard,
    AssetApprovalCard,
    CampaignOptimizationPanel,
    CampaignStudioShell,
    AssetStudioCanvas,
)
MACRO_NAMES = frozenset(m.__a2ui_macro__.name for m in CAMPAIGN_STUDIO_MACROS)


@functools.lru_cache(maxsize=1)
def load_base_catalog() -> Catalog:
    """Loads the bundled Gemini Enterprise v1.0 composite catalog."""
    raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return Catalog.from_json(raw)


@functools.lru_cache(maxsize=1)
def get_base_catalog_config() -> CatalogConfig:
    """Returns a `CatalogConfig` wrapping the bundled v1.0 composite catalog."""
    return CatalogConfig.from_path(
        str(CATALOG_PATH), protocol_version=A2UI_PROTOCOL_VERSION
    )


@functools.lru_cache(maxsize=2)
def _cached_macro_expander(
    on_error: Literal["passthrough", "raise"],
) -> MacroExpander:
    base_catalog = load_base_catalog()
    return MacroExpander(
        CAMPAIGN_STUDIO_MACROS,
        base_catalogs=[base_catalog],
        protocol_version=A2UI_PROTOCOL_VERSION,
        on_error=on_error,
    )


def create_macro_expander(
    *,
    passthrough_components: Optional[Sequence[str]] = None,
    on_error: Literal["passthrough", "raise"] = "raise",
) -> MacroExpander:
    """Creates an official `MacroExpander` bound to the v1.0 composite catalog."""
    if passthrough_components is None:
        return _cached_macro_expander(on_error)
    base_catalog = load_base_catalog()
    return MacroExpander(
        CAMPAIGN_STUDIO_MACROS,
        base_catalogs=[base_catalog],
        passthrough_components=passthrough_components,
        protocol_version=A2UI_PROTOCOL_VERSION,
        on_error=on_error,
    )


@functools.lru_cache(maxsize=1)
def get_inference_catalog() -> CatalogApi:
    """Returns the inference catalog with synthesized macro schemas and updated `$defs.anyComponent`."""
    base_catalog = load_base_catalog()
    expander = create_macro_expander()
    return expander.transform_to_inference_catalog(base_catalog)


def _assert_unique_component_ids(components: Sequence[Any], *, stage: str) -> None:
    """Ensures every component is a JSON object with a non-empty unique string `id`."""
    seen: set[str] = set()
    for index, comp in enumerate(components):
        if not isinstance(comp, Mapping):
            raise A2uiValidationError(
                f"{stage}: component at index {index} must be a JSON object."
            )
        comp_id = comp.get("id")
        if not isinstance(comp_id, str) or not comp_id.strip():
            raise A2uiValidationError(
                f"{stage}: component at index {index} is missing required non-empty"
                " 'id'."
            )
        if comp_id in seen:
            raise A2uiValidationError(f"{stage}: duplicate component id '{comp_id}'.")
        seen.add(comp_id)


def expand_macro_messages(
    messages: Sequence[Mapping[str, Any]],
    *,
    expander: Optional[MacroExpander] = None,
) -> list[dict[str, Any]]:
    """Lowers macro component envelopes to v1.0 primitives using `to_message_dicts`.

    Non-component envelopes (such as `updateDataModel` and `deleteSurface`) pass
    through verbatim so v1.0 key deletions (`"value": null`) are preserved.
    """
    active_expander = expander or create_macro_expander(on_error="raise")
    lowered: list[dict[str, Any]] = []

    for index, raw_msg in enumerate(messages):
        if not isinstance(raw_msg, Mapping):
            raise A2uiValidationError(f"Message {index} must be a JSON object.")

        msg_dict = dict(raw_msg)
        envelope_keys = set(msg_dict.keys()) - {"version"}
        if not (envelope_keys & _COMPONENT_ENVELOPE_KEYS):
            # Pass non-component envelopes (e.g. updateDataModel with value=None)
            # straight through without routing through MacroExpander.
            lowered.append(msg_dict)
            continue

        if "updateComponents" in msg_dict and isinstance(
            msg_dict["updateComponents"], Mapping
        ):
            raw_comps = msg_dict["updateComponents"].get("components", [])
            if isinstance(raw_comps, list):
                _assert_unique_component_ids(raw_comps, stage="input updateComponents")
        if "createSurface" in msg_dict and isinstance(
            msg_dict["createSurface"], Mapping
        ):
            inline_comps = msg_dict["createSurface"].get("components")
            if isinstance(inline_comps, list):
                _assert_unique_component_ids(inline_comps, stage="input createSurface")

        typed = _MESSAGE_ADAPTER.validate_python(msg_dict)
        expanded_models = active_expander.transform_to_transport([typed])
        expanded_dicts = to_message_dicts(expanded_models)
        for out_msg in expanded_dicts:
            if "updateComponents" in out_msg:
                _assert_unique_component_ids(
                    out_msg["updateComponents"].get("components", []),
                    stage="expanded updateComponents",
                )
            if "createSurface" in out_msg and isinstance(
                out_msg["createSurface"].get("components"), list
            ):
                _assert_unique_component_ids(
                    out_msg["createSurface"]["components"],
                    stage="expanded createSurface",
                )
            lowered.append(out_msg)

    return lowered
