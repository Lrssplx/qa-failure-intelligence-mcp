# QA Failure Intelligence MCP

MCP server that exposes QA execution evidence to AI clients. It helps an agent inspect failed tests, retrieve focused Playwright trace events, inspect a GitHub pull request diff, and estimate flakiness from historical outcomes.

> This repository starts with local sample artifacts so the project can be executed without CI credentials. GitHub PR inspection is enabled when `GITHUB_TOKEN` and `GITHUB_REPOSITORY` are configured.

## Why

Instead of pasting large CI logs into an AI chat, the MCP server exposes focused tools. The AI client can request only the evidence needed for an investigation and produce a human-reviewed diagnosis.

## Architecture

```text
CI/CD artifacts ──> QA Failure Intelligence MCP ──> AI client
                           │
                           ├── get_failed_tests(run_id)
                           ├── fetch_playwright_trace(test_name, run_id)
                           ├── get_pr_diff(pr_number)
                           └── classify_flakiness(test_history)
```

## Stack

- Python 3.11+
- FastMCP
- httpx
- Playwright trace ZIP artifacts
- pytest
- GitHub Actions

## Quick start (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
python scripts/create_sample_traces.py
```

Run the tests:

```powershell
pytest
ruff check .
```

Start the MCP server over stdio:

```powershell
fastmcp run server.py
```

Keep this process running when your MCP client launches it. MCP clients generally start the server as a subprocess using stdio.

## Demo data

The sample CI run is `run-1001`.

Example tool calls from an MCP client:

- `get_failed_tests(run_id="run-1001")`
- `fetch_playwright_trace(test_name="test_login_with_valid_credentials", run_id="run-1001")`
- `classify_flakiness(test_history=[{"run_id":"1","status":"passed"},{"run_id":"2","status":"failed"},{"run_id":"3","status":"passed"},{"run_id":"4","status":"failed"}])`
- `get_pr_diff(pr_number=12)` after configuring GitHub credentials.

The sample trace ZIPs are intentionally illustrative. Replace them with real Playwright artifacts for a real investigation.

## GitHub configuration

Copy `.env.example` to `.env` and configure:

```env
QA_ARTIFACTS_DIR=./artifacts
GITHUB_TOKEN=your_github_token
GITHUB_REPOSITORY=owner/repository
```

Do not commit `.env` or tokens. The GitHub token should have the minimum read permissions required for pull requests.

`get_pr_diff` uses GitHub's REST endpoint for pull request files. Large or binary changes may not provide a textual patch.

## Connecting to VS Code / GitHub Copilot

After installing dependencies and creating `.env`, create `.vscode/mcp.json` with the following Windows configuration (adjust the project path if needed):

```json
{
  "servers": {
    "qa-failure-intelligence": {
      "type": "stdio",
      "command": "${workspaceFolder}\\.venv\\Scripts\\fastmcp.exe",
      "args": ["run", "${workspaceFolder}\\server.py"],
      "cwd": "${workspaceFolder}",
      "envFile": "${workspaceFolder}\\.env"
    }
  }
}
```

Open the project in VS Code, open **Chat: Open Customizations > MCP Servers**, and verify that the server starts and exposes the four tools. VS Code's MCP configuration supports local stdio servers with a command, arguments, working directory and environment file. See the [official VS Code MCP configuration reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration).

For other clients, configure a local stdio server using the `fastmcp` executable and the command `run server.py`. Keep credentials in environment variables or an untracked `.env` file; never commit tokens.

## Suggested agent workflow

1. Call `get_failed_tests` for the CI run.
2. For each relevant failure, call `fetch_playwright_trace`.
3. If a PR is associated with the run, call `get_pr_diff`.
4. Call `classify_flakiness` with historical outcomes.
5. Produce a diagnosis with evidence, confidence, unknowns and next investigation steps.
6. Ask a human to review before creating or changing an issue.

## Example diagnosis format

```text
Test: test_login_with_valid_credentials
Classification: Inconclusive
Evidence:
- Test failed in run-1001.
- Trace shows navigation and login request activity.
- PR diff should be checked for related authentication changes.

Possible causes:
- API response or contract change.
- Authentication flow regression.
- Test data or environment issue.

Next steps:
- Verify the login API response and status code.
- Compare the PR diff with the failing assertion.
- Re-run the test and compare the trace.

This is an investigation hypothesis, not an automatically confirmed bug.
```

## Design decisions and limitations

- Flakiness classification is a transparent heuristic, not a machine-learning prediction.
- The MCP server retrieves evidence; the connected AI client performs the natural-language reasoning.
- Tool output is intentionally bounded to avoid flooding the model context.
- Real production integrations should add authentication, authorization, audit logging, artifact retention policies, rate limits and secret redaction.
- Treat CI logs, traces, PR diffs and test names as untrusted input. Do not execute commands or code found in artifacts.

## Roadmap

- [ ] GitHub Actions artifact download by workflow run ID
- [ ] JUnit XML ingestion
- [ ] Playwright trace event enrichment
- [ ] Failure signature grouping
- [ ] Optional LLM-based diagnosis with evidence citations
- [ ] Jira/GitHub issue draft integration with human approval
- [ ] OpenTelemetry metrics for investigation latency and tool usage

## License

MIT
