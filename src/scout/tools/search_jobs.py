"""The jobs API exposed to the model as a LangChain tool (`@tool`).

The tool returns two things (`content_and_artifact`):
- content: a one-line summary the *model* reads (counts, errors), cheap in tokens;
- artifact: the full `SearchResult` the *graph* keeps, so postings never pass through the LLM here.
"""

from __future__ import annotations

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from scout.markets import is_supported, supported_list
from scout.schemas import SearchResult
from scout.tools.adzuna import JobSearch


class SearchJobsInput(BaseModel):
    what: str = Field(description="One job-title search string, e.g. 'Data Analyst'.")
    where: str = Field(description="City or region, e.g. 'Bangalore' or 'Texas'. Empty string = whole country.")
    country: str = Field(description=f"Two-letter lowercase country code. Supported: {supported_list()}.")
    max_days_old: int = Field(30, description="Only postings from the last N days (1-365).")
    max_results: int = Field(100, description="How many postings to fetch for this query (10-250).")


MAX_RESULTS_PER_QUERY = 250


def make_search_jobs_tool(client: JobSearch) -> BaseTool:
    @tool("search_jobs", args_schema=SearchJobsInput, response_format="content_and_artifact")
    def search_jobs(
        what: str, where: str, country: str, max_days_old: int = 30, max_results: int = 100
    ) -> tuple[str, SearchResult]:
        """Search live job postings on the Adzuna jobs API. Call it once per job-title variant."""
        country = country.strip().lower()
        if not is_supported(country):
            err = f"country '{country}' is not covered by the jobs API"
            return f"ERROR: {err}", SearchResult(error=err)
        result = client.search_postings(
            country=country,
            what=what,
            where=where,
            max_days_old=min(max(int(max_days_old), 1), 365),
            max_results=min(max(int(max_results), 10), MAX_RESULTS_PER_QUERY),
        )
        summary = (
            f"'{what}' in '{where or country.upper()}': fetched {len(result.postings)} postings "
            f"({result.total_available if result.total_available is not None else '?'} available)."
        )
        if result.error:
            summary += f" ERROR: {result.error}"
        return summary, result

    return search_jobs
