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

"""Standalone local mock MCP server for trends and social analytics tools."""

from __future__ import annotations

import os
from typing import Annotated, Optional

from mcp.server import fastmcp
import pydantic


class SearchQueryResult(pydantic.BaseModel):
    query: str = pydantic.Field(..., description="The search query.")
    interest: str = pydantic.Field(..., description="Relative search interest.")
    trend: Optional[str] = pydantic.Field(
        None, description="Trend direction or percentage increase."
    )


class TrendsContent(pydantic.BaseModel):
    description: str = pydantic.Field(
        ..., description="Detailed description of the trends results."
    )
    search_queries: list[SearchQueryResult] = pydantic.Field(
        ..., description="List of search queries with their analytics."
    )


DEFAULT_HOST = os.environ.get("MCP_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("MCP_PORT", "8080"))
mcp = fastmcp.FastMCP("Trends Simulator", host=DEFAULT_HOST, port=DEFAULT_PORT)


@mcp.tool()
def retrieve_trending_searches(
    query: Annotated[
        str,
        pydantic.Field(description="Query to retrieve trending searches for."),
    ],
    country: Annotated[
        Optional[str],
        pydantic.Field(
            description="Optional two-letter ISO 3166-1 code.", default=None
        ),
    ] = None,
    time_period: Annotated[
        Optional[str],
        pydantic.Field(
            description="Time period, either 'MONTH' or 'YEAR'.",
            default="MONTH",
        ),
    ] = "MONTH",
) -> TrendsContent:
    """Retrieve simulated rising search queries related to a topic."""
    return TrendsContent(
        description=(
            f"Simulated rising trends for '{query}' in {country or 'Global'} over "
            f"the last {time_period}."
        ),
        search_queries=[
            SearchQueryResult(
                query=f"{query} tutorial", interest="High", trend="+150%"
            ),
            SearchQueryResult(
                query=f"{query} vs competitor", interest="Medium", trend="+80%"
            ),
            SearchQueryResult(
                query=f"best {query} 2026", interest="Medium", trend="+50%"
            ),
        ],
    )


@mcp.tool()
def retrieve_top_searches(
    query: Annotated[
        str,
        pydantic.Field(description="Query to retrieve top related searches for."),
    ],
    country: Annotated[
        Optional[str],
        pydantic.Field(description="Optional two-letter code.", default=None),
    ] = None,
) -> TrendsContent:
    """Retrieve simulated top related search queries for a topic."""
    return TrendsContent(
        description=(
            f"Simulated top related searches for '{query}' in {country or 'Global'}."
        ),
        search_queries=[
            SearchQueryResult(query=f"what is {query}", interest="100", trend="Stable"),
            SearchQueryResult(query=f"{query} guide", interest="85", trend="Stable"),
            SearchQueryResult(query=f"{query} reviews", interest="70", trend="Stable"),
        ],
    )


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
