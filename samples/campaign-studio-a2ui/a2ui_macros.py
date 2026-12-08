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

All 10 macros lower server-side through the official A2UI v1.0 `MacroExpander` into
primitives from the bundled Gemini Enterprise composite catalog
(`gemini_enterprise_composite_catalog.json`).

Note on catalog URI: `COMPOSITE_CATALOG_ID` follows the Gemini Enterprise v1.0
catalog identifier convention. Because the hosted `v1_0` URL on `gstatic.com` is not
yet publicly published, this sample loads the full JSON Schema from the bundled local
`gemini_enterprise_composite_catalog.json` file.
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
    DynamicBoolean,
    DynamicNumber,
    DynamicString,
    DynamicValue,
)
from a2ui.core import A2uiValidationError, Catalog, CatalogApi
from a2ui.core.schema import AgentToRendererMessage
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


def _event(name: str, context: Optional[dict[str, Any]] = None) -> Action:
    """Creates an A2UI v1.0 event action without stringifying dynamic bindings."""
    return Action(event=ActionEvent(name=name, context=context))


# ---------------------------------------------------------------------------
# Declarative macro parameter sub-models
# ---------------------------------------------------------------------------


class TrendItem(BaseModel):
    """Summary row for a breakout trend."""

    id: str = "trend-1"
    title: str
    category: str = "Culture"
    region: str = "Global"
    growth: str = "+120%"
    summary: str = ""


class VideoItem(BaseModel):
    """Representative curated video reference."""

    title: str
    channel: str
    views: str
    url: str = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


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
    sentiment: str = "Positive"


class VariantItem(BaseModel):
    """Aspect-ratio ad creative variant."""

    name: str
    ratio: str
    dimensions: str
    status: str = "Aligned"
    notes: str = ""


class ComplianceCheckItem(BaseModel):
    """Single check in the 12-point brand and legal compliance audit."""

    dimension: str
    category: str = "Brand"
    status: str = "Aligned"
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
# Official A2UI v1.0 `@macro` definitions
# ---------------------------------------------------------------------------


@macro
def TrendInsightCard(
    trend_name: DynamicString,
    category: DynamicString = "Culture",
    growth_badge: DynamicString = "+180%",
    summary: DynamicString = "Sustained creator velocity across short- and long-form video.",
    trend_id: str = "trend-1",
) -> MaterialCard:
    """Compact summary card for one cultural or market trend.

    Args:
        trend_name: Display title or data binding for the trend.
        category: Category label (e.g. Collectibles, Beverage, Tech).
        growth_badge: Relative growth indicator badge.
        summary: Short 1-2 sentence trend explanation.
        trend_id: Stable identifier emitted in the `click_trend` action context.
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
    growth_badge: DynamicString = "+240% search interest",
    active_tab: int = 0,
    selected_platform: str = "all",
    top_videos: Optional[Sequence[VideoItem]] = None,
    sources: Optional[Sequence[SourceItem]] = None,
    social_posts: Optional[Sequence[SocialPostItem]] = None,
    velocity_points: Optional[Sequence[int]] = None,
) -> MaterialColumn:
    """Full Scenario 1 Trend Discovery & Deep-Dive Analysis surface.

    Args:
        trend_name: Trend title or `{"@path": ...}` binding preserved in actions.
        summary: Executive summary of the trend.
        key_identifiers: Core hashtags, products, and audio/visual cues.
        user_participation: How creators and audiences participate.
        audience_profile: Demographics and communities driving growth.
        timeline: Key milestones from emergence to peak velocity.
        growth_badge: Growth delta pill shown in the header.
        active_tab: Default tab index (0 = Overview, 1 = Engagement & Social).
        selected_platform: Active social filter (`all`, `youtube`, `tiktok`).
        top_videos: Representative curated video references.
        sources: Grounded publisher citations.
        social_posts: Ranked social posts table rows.
        velocity_points: Trailing relative engagement scores (0-100).
    """
    videos = list(top_videos or [])
    citations = list(sources or [])
    posts = list(social_posts or [])
    series = list(velocity_points or [18, 26, 35, 49, 64, 78, 86, 94, 91, 96])

    video_cards: list[ComponentBuilderNode] = [
        MaterialCard(
            appearance="outlined",
            children=[
                MaterialText(text=video.title, usageHint="subtitle1"),
                MaterialText(
                    text=f"{video.channel} · {video.views}",
                    usageHint="caption",
                ),
                MaterialButton(
                    label="Open video",
                    variant="basic",
                    action=_event(
                        "playVideo", {"url": video.url, "title": video.title}
                    ),
                ),
            ],
        )
        for video in videos[:4]
    ]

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

    vega_values = [
        {
            "day": f"D-{len(series) - idx}",
            "score": score,
            "window": "Processing" if idx >= max(0, len(series) - 3) else "Verified",
        }
        for idx, score in enumerate(series)
    ]
    velocity_chart = VegaChart(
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

    engagement_children: list[ComponentBuilderNode] = [
        MaterialCard(
            appearance="outlined",
            children=[
                MaterialText(
                    text="Engagement Velocity (Verified vs. Processing Window)",
                    usageHint="h4",
                ),
                velocity_chart,
            ],
        ),
        MaterialChips(
            value=selected_platform,
            options=[
                SelectOption(label="All Platforms", value="all"),
                SelectOption(label="YouTube", value="youtube"),
                SelectOption(label="TikTok", value="tiktok"),
            ],
            action=_event("selectPlatformFilter", {"trend_name": trend_name}),
        ),
        MaterialTable(
            caption="Ranked social video posts",
            columns=[
                TableColumn(header="Creator", field="creator"),
                TableColumn(header="Platform", field="platform"),
                TableColumn(header="Caption", field="caption"),
                TableColumn(header="Views", field="views"),
                TableColumn(header="Sentiment", field="sentiment"),
            ],
            rows=post_rows
            or [{
                "creator": "@creator_sample",
                "platform": "YouTube",
                "caption": "Hands-on walkthrough and first impressions.",
                "views": "1.2M",
                "sentiment": "Positive",
            }],
        ),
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
                activeTab=active_tab,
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
    subtitle: DynamicString = "Ranked cultural and search momentum signals.",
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
        MaterialCard(
            appearance="outlined",
            children=[
                MaterialRow(
                    justify="spaceBetween",
                    align="center",
                    children=[
                        MaterialText(text=item.title, usageHint="h4"),
                        MaterialText(text=item.growth, usageHint="caption"),
                    ],
                ),
                MaterialText(
                    text=f"{item.category} · {item.region}",
                    usageHint="subtitle2",
                ),
                MaterialText(
                    text=item.summary or "Breakout momentum.", usageHint="body2"
                ),
                MaterialButton(
                    label="Deep-dive trend",
                    variant="stroked",
                    color="primary",
                    action=_event(
                        "click_trend",
                        {"trend_id": item.id, "trend_name": item.title},
                    ),
                ),
            ],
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
    plan_status: DynamicString = "In Review",
    total_budget_label: DynamicString = "$500K",
    projected_roas_label: DynamicString = "4.2x",
    spotlight_trend: DynamicString = "Rising collector collaboration velocity.",
) -> MaterialCard:
    """Executive overview card summarizing campaign readiness and KPIs.

    Args:
        campaign_title: Name of the campaign.
        plan_status: Current workflow status badge.
        total_budget_label: Formatted total budget label.
        projected_roas_label: Expected return on ad spend.
        spotlight_trend: One-line summary of the anchor trend.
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
            MaterialProgressBar(value=72, mode="determinate", color="primary"),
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
    total_budget_k: int = 500,
    channels: Optional[Sequence[MmmChannelItem]] = None,
) -> MaterialCard:
    """Interactive budget slider and channel ROAS comparison panel.

    Args:
        heading: Panel title.
        total_budget_k: Total campaign budget in thousands of USD.
        channels: Channel-level allocation and ROAS projections.
    """
    rows = list(channels or [])
    if not rows:
        rows = [
            MmmChannelItem(
                channel="YouTube Shorts",
                current_pct=30,
                recommended_pct=40,
                current_roas="3.8x",
                projected_roas="4.6x",
            ),
            MmmChannelItem(
                channel="Demand Gen",
                current_pct=25,
                recommended_pct=30,
                current_roas="3.4x",
                projected_roas="4.1x",
            ),
            MmmChannelItem(
                channel="Search",
                current_pct=30,
                recommended_pct=20,
                current_roas="4.0x",
                projected_roas="4.2x",
            ),
            MmmChannelItem(
                channel="Display",
                current_pct=15,
                recommended_pct=10,
                current_roas="2.1x",
                projected_roas="2.5x",
            ),
        ]
    return MaterialCard(
        appearance="outlined",
        children=[
            MaterialText(text=heading, usageHint="h3"),
            MaterialText(
                text=f"Total Budget Scenario: ${total_budget_k}K",
                usageHint="subtitle2",
            ),
            MaterialSlider(
                value=total_budget_k,
                min=100,
                max=2000,
                step=25,
                ariaLabel="Total campaign budget in thousands",
            ),
            MaterialTable(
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
            ),
            MaterialButton(
                label="Apply recommended mix",
                variant="raised",
                color="primary",
                action=_event(
                    "applyMmmOptimization", {"total_budget_k": total_budget_k}
                ),
            ),
        ],
    )


@macro
def CampaignStudioShell(
    campaign_title: DynamicString,
    campaign_subtitle: DynamicString = "End-to-end A2UI v1.0 multi-agent marketing workspace.",
    active_tab: int = 0,
    plan_status: DynamicString = "In Review",
    total_budget_k: int = 500,
    spotlight_trend: DynamicString = "LEGO Icons Dragon Ball Shenron Set (+240%)",
    persona_summary: DynamicString = "Adult anime & collector-tier builders (18-44, 58% share).",
    brief_objective: DynamicString = "Drive launch-week awareness and Demand Gen conversions.",
    asset_summary: DynamicString = "4 multi-ratio ad variants queued for compliance sign-off.",
    mmm_channels: Optional[Sequence[MmmChannelItem]] = None,
) -> MaterialColumn:
    """Six-tab Campaign Studio workspace shell.

    Args:
        campaign_title: Campaign heading.
        campaign_subtitle: Supporting sub-heading.
        active_tab: Active tab index (0..5).
        plan_status: Status label.
        total_budget_k: Total budget in thousands of USD.
        spotlight_trend: Highlighted anchor trend text.
        persona_summary: Primary persona highlight.
        brief_objective: Campaign brief objective.
        asset_summary: Creative readiness highlight.
        mmm_channels: Optional channel allocation rows for the Optimize tab.
    """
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
                activeTab=active_tab,
                tabs=[
                    MaterialTabEntry(
                        label="Overview",
                        content=MaterialCard(
                            appearance="raised",
                            children=[
                                MaterialText(text="Campaign Readiness", usageHint="h4"),
                                MaterialText(text=spotlight_trend, usageHint="body1"),
                                MaterialProgressBar(value=75, mode="determinate"),
                            ],
                        ),
                    ),
                    MaterialTabEntry(
                        label="Explore Trends",
                        content=MaterialCard(
                            appearance="outlined",
                            children=[
                                MaterialText(text="Anchor Trend", usageHint="h4"),
                                MaterialText(text=spotlight_trend, usageHint="body1"),
                            ],
                        ),
                    ),
                    MaterialTabEntry(
                        label="Personas",
                        content=MaterialCard(
                            appearance="outlined",
                            children=[
                                MaterialText(text="Target Personas", usageHint="h4"),
                                MaterialText(text=persona_summary, usageHint="body1"),
                            ],
                        ),
                    ),
                    MaterialTabEntry(
                        label="Campaign Brief",
                        content=MaterialCard(
                            appearance="outlined",
                            children=[
                                MaterialText(text="Master Brief", usageHint="h4"),
                                MaterialText(text=brief_objective, usageHint="body1"),
                                MaterialButton(
                                    label="Approve brief",
                                    variant="raised",
                                    color="primary",
                                    action=_event(
                                        "approveBrief",
                                        {"campaign_title": campaign_title},
                                    ),
                                ),
                            ],
                        ),
                    ),
                    MaterialTabEntry(
                        label="Assets & Approvals",
                        content=MaterialCard(
                            appearance="outlined",
                            children=[
                                MaterialText(text="Creative Queue", usageHint="h4"),
                                MaterialText(text=asset_summary, usageHint="body1"),
                            ],
                        ),
                    ),
                    MaterialTabEntry(
                        label="Optimize & MMM",
                        content=MaterialColumn(
                            children=[
                                MaterialText(
                                    text=f"Scenario Budget: ${total_budget_k}K",
                                    usageHint="h4",
                                ),
                                MaterialTable(
                                    caption="Channel allocation mix",
                                    columns=[
                                        TableColumn(header="Channel", field="channel"),
                                        TableColumn(
                                            header="Current %", field="current"
                                        ),
                                        TableColumn(header="Target %", field="target"),
                                        TableColumn(header="ROAS", field="roas"),
                                    ],
                                    rows=[
                                        {
                                            "channel": ch.channel,
                                            "current": f"{ch.current_pct}%",
                                            "target": f"{ch.recommended_pct}%",
                                            "roas": ch.projected_roas,
                                        }
                                        for ch in (
                                            list(mmm_channels)
                                            if mmm_channels
                                            else [
                                                MmmChannelItem(
                                                    channel="YouTube",
                                                    current_pct=40,
                                                    recommended_pct=45,
                                                    current_roas="3.9x",
                                                    projected_roas="4.5x",
                                                ),
                                                MmmChannelItem(
                                                    channel="Demand Gen",
                                                    current_pct=30,
                                                    recommended_pct=35,
                                                    current_roas="3.5x",
                                                    projected_roas="4.2x",
                                                ),
                                                MmmChannelItem(
                                                    channel="Search",
                                                    current_pct=30,
                                                    recommended_pct=20,
                                                    current_roas="4.1x",
                                                    projected_roas="4.3x",
                                                ),
                                            ]
                                        )
                                    ],
                                ),
                            ]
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
    ad_format: DynamicString = "Demand Gen (single image)",
    brand_guideline: DynamicString = "Core Brand Guidelines",
    language: DynamicString = "English (US)",
    compliance_summary: DynamicString = "1 Critical · 1 Suggestion · 1 Aligned",
    version_number: int = 1,
    active_tab: int = 0,
    variants: Optional[Sequence[VariantItem]] = None,
    compliance_checks: Optional[Sequence[ComplianceCheckItem]] = None,
) -> MaterialColumn:
    """Scenario 2 Creative Asset Studio & Brand/Legal Compliance surface.

    Args:
        campaign_name: Campaign title or dynamic binding.
        headline: Primary ad headline.
        description: Primary ad body copy.
        ad_format: Target ad format label.
        brand_guideline: Active brand guidelines profile.
        language: Target localization language.
        compliance_summary: Summary count of compliance check severities.
        version_number: Creative revision number (v1, v2, ...).
        active_tab: Active tab index (0 = Variants, 1 = Compliance, 2 = Guidance).
        variants: Multi-aspect-ratio variant specifications.
        compliance_checks: Brand, legal, and quality compliance audit items.
    """
    variant_list = list(variants or []) or [
        VariantItem(
            name="Landscape Hero",
            ratio="1.91:1",
            dimensions="1200 x 628",
            status="Suggestion",
            notes="Keep headline inside 12% outer safe zone.",
        ),
        VariantItem(
            name="Square Feed",
            ratio="1:1",
            dimensions="1200 x 1200",
            status="Aligned",
            notes="Centered focal subject with high contrast.",
        ),
        VariantItem(
            name="Vertical Social",
            ratio="4:5",
            dimensions="960 x 1200",
            status="Aligned",
            notes="Balanced margin above CTA bar.",
        ),
        VariantItem(
            name="Shorts & Stories",
            ratio="9:16",
            dimensions="1080 x 1920",
            status="Critical",
            notes="Unsubstantiated superlative in overlay copy.",
        ),
    ]
    checks = list(compliance_checks or []) or [
        ComplianceCheckItem(
            dimension="Claim Substantiation",
            category="Legal",
            status="Critical",
            finding="Avoid absolute superlatives without cited proof.",
            remediation="Replace absolute claim with verifiable product phrasing.",
        ),
        ComplianceCheckItem(
            dimension="Safe-Zone Margins",
            category="Quality",
            status="Suggestion",
            finding="Bottom text sits near the 9:16 overlay region.",
            remediation="Preserve 15% bottom margin for platform UI chrome.",
        ),
        ComplianceCheckItem(
            dimension="Brand Voice & Tone",
            category="Brand",
            status="Aligned",
            finding="Clear, customer-focused copy aligned with guidelines.",
            remediation="None required.",
        ),
    ]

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
                        label="Generate v2 Brand-Safe Remix",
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
                activeTab=active_tab,
                tabs=[
                    MaterialTabEntry(
                        label="Aspect-Ratio Variants",
                        content=MaterialTable(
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
                        ),
                    ),
                    MaterialTabEntry(
                        label="Compliance Audit",
                        content=MaterialTable(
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
                        ),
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


def create_macro_expander(
    *,
    passthrough_components: Optional[Sequence[str]] = None,
    on_error: Literal["passthrough", "raise"] = "raise",
) -> MacroExpander:
    """Creates an official `MacroExpander` bound to the v1.0 composite catalog."""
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


def format_macro_catalog_prompt_snippet(
    macro_names: Optional[Sequence[str]] = None,
) -> str:
    """Formats concise synthesized JSON Schemas for injection into agent prompts."""
    inf_json = get_inference_catalog().to_json()
    all_components: Mapping[str, Any] = inf_json.get("components", {})
    selected = list(macro_names) if macro_names else sorted(MACRO_NAMES)
    subset = {name: all_components[name] for name in selected if name in all_components}
    return (
        "Allowed A2UI v1.0 macro schemas (every component MUST include a unique string "
        '`id` and `component` name; use `{"@path": "/..."}` for dynamic bindings):\n'
        + json.dumps(subset, indent=2)
    )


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
    """Validates pre-conditions and lowers macro messages into v1.0 primitives."""
    active_expander = expander or create_macro_expander(on_error="raise")
    typed_messages: list[AgentToRendererMessage] = []
    for index, raw_msg in enumerate(messages):
        if not isinstance(raw_msg, Mapping):
            raise A2uiValidationError(f"Message {index} must be a JSON object.")
        if "updateComponents" in raw_msg and isinstance(
            raw_msg["updateComponents"], Mapping
        ):
            raw_comps = raw_msg["updateComponents"].get("components", [])
            if isinstance(raw_comps, list):
                _assert_unique_component_ids(raw_comps, stage="input updateComponents")
        if "createSurface" in raw_msg and isinstance(raw_msg["createSurface"], Mapping):
            inline_comps = raw_msg["createSurface"].get("components")
            if isinstance(inline_comps, list):
                _assert_unique_component_ids(inline_comps, stage="input createSurface")
        typed_messages.append(_MESSAGE_ADAPTER.validate_python(dict(raw_msg)))

    lowered_models = active_expander.transform_to_transport(typed_messages)
    lowered = [
        msg.model_dump(by_alias=True, exclude_none=True) for msg in lowered_models
    ]
    for msg in lowered:
        if "updateComponents" in msg:
            _assert_unique_component_ids(
                msg["updateComponents"].get("components", []),
                stage="expanded updateComponents",
            )
        if "createSurface" in msg and isinstance(
            msg["createSurface"].get("components"), list
        ):
            _assert_unique_component_ids(
                msg["createSurface"]["components"],
                stage="expanded createSurface",
            )
    return lowered
