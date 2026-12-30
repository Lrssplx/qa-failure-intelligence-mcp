"""MCP entry point. Run with: fastmcp run server.py"""

from fastmcp import FastMCP

from qa_failure_intelligence.services import (
    classify_flakiness_service,
    fetch_playwright_trace_service,
    get_failed_tests_service,
    get_pr_diff_service,
)

mcp = FastMCP(
    name="QA Failure Intelligence",
    instructions=(
        "You are connected to QA execution evidence. Use the tools to inspect failed "
        "tests, retrieve relevant Playwright trace events, inspect a GitHub pull request "
        "diff, and estimate flakiness from historical outcomes. Treat tool output as "
        "evidence, not as an automatic final verdict. Explain uncertainty."
    ),
)


@mcp.tool
def get_failed_tests(run_id: str) -> dict:
    """Return failed test cases and their evidence references for a CI run."""
    return get_failed_tests_service(run_id)


@mcp.tool
def fetch_playwright_trace(test_name: str, run_id: str) -> dict:
    """Extract a concise set of relevant events from a test's Playwright trace ZIP."""
    return fetch_playwright_trace_service(test_name, run_id)


@mcp.tool
def get_pr_diff(pr_number: int) -> dict:
    """Retrieve changed files and patches from the configured GitHub repository PR."""
    return get_pr_diff_service(pr_number)


@mcp.tool
def classify_flakiness(test_history: list[dict[str, str]]) -> dict:
    """
    Estimate whether a test is flaky from chronological outcomes.
    Each item must contain run_id and status (passed, failed, skipped).
    """
    return classify_flakiness_service(test_history)


if __name__ == "__main__":
    mcp.run(transport="stdio")
