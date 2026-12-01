"""Standalone Mock MCP Server for Trends and Social Analytics tools."""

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


mcp = fastmcp.FastMCP("Trends Simulator", host="0.0.0.0", port=8080)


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
    subregion: Annotated[
        Optional[str],
        pydantic.Field(
            description="Optional ISO 3166-1 subdivision.", default=None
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
  """Retrieve Google Trends 'rising' queries related to a specific term."""
  return TrendsContent(
      description=(
          f"Simulated rising trends for '{query}' in {country or 'Global'} over"
          f" the last {time_period}."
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
        pydantic.Field(
            description="Query to retrieve top related searches for."
        ),
    ],
    country: Annotated[
        Optional[str],
        pydantic.Field(description="Optional two-letter code.", default=None),
    ] = None,
    subregion: Annotated[
        Optional[str],
        pydantic.Field(description="Optional subdivision.", default=None),
    ] = None,
    time_period: Annotated[
        Optional[str],
        pydantic.Field(
            description="Time period, either 'MONTH' or 'YEAR'.",
            default="MONTH",
        ),
    ] = "MONTH",
) -> TrendsContent:
  """Retrieve Google Trends 'top' queries related to a specific term."""
  return TrendsContent(
      description=f"Simulated top related searches for '{query}'.",
      search_queries=[
          SearchQueryResult(
              query=f"what is {query}", interest="100", trend="Stable"
          ),
          SearchQueryResult(
              query=f"{query} download", interest="85", trend="Stable"
          ),
          SearchQueryResult(
              query=f"{query} documentation", interest="70", trend="Stable"
          ),
      ],
  )


@mcp.tool()
def retrieve_trends_for_queries(
    queries: Annotated[
        list[str],
        pydantic.Field(description="Queries to look up trend data for."),
    ],
    country: Annotated[
        Optional[str],
        pydantic.Field(description="Optional two-letter code.", default=None),
    ] = None,
    subregion: Annotated[
        Optional[str],
        pydantic.Field(description="Optional subdivision.", default=None),
    ] = None,
    time_period: Annotated[
        Optional[str],
        pydantic.Field(
            description="Time period, either 'MONTH' or 'YEAR'.",
            default="MONTH",
        ),
    ] = "MONTH",
) -> TrendsContent:
  """Retrieve Google Trends data for a specific list of queries."""
  return TrendsContent(
      description=f"Simulated comparison for {queries}.",
      search_queries=[
          SearchQueryResult(
              query=q, interest=str(50 + (i * 10)), trend="Varies"
          )
          for i, q in enumerate(queries)
      ],
  )


@mcp.tool()
def retrieve_entities_from_collection(
    collection_name: Annotated[
        str, pydantic.Field(description="The thematic collection name.")
    ],
    country: Annotated[
        Optional[str],
        pydantic.Field(description="Optional two-letter code.", default=None),
    ] = None,
    subregion: Annotated[
        Optional[str],
        pydantic.Field(description="Optional subdivision.", default=None),
    ] = None,
) -> TrendsContent:
  """Retrieve Google Trends for a thematic collection."""
  return TrendsContent(
      description=f"Simulated trends for collection '{collection_name}'.",
      search_queries=[
          SearchQueryResult(
              query=f"{collection_name} item 1", interest="90", trend="Up"
          ),
          SearchQueryResult(
              query=f"{collection_name} item 2", interest="60", trend="Down"
          ),
      ],
  )


if __name__ == "__main__":
  mcp.run(transport="streamable-http")
