from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

import httpx

from .config import artifacts_dir, github_repository, github_token

MAX_TRACE_EVENTS = 40
MAX_PATCH_CHARS = 8_000
VALID_STATUSES = {"passed", "failed", "skipped"}


def _safe_run_id(run_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", run_id):
        raise ValueError("run_id contains unsupported characters.")
    return run_id


def _load_run(run_id: str) -> tuple[dict[str, Any], Path]:
    safe_id = _safe_run_id(run_id)
    run_dir = (artifacts_dir() / "runs" / safe_id).resolve()
    base = (artifacts_dir() / "runs").resolve()

    # Prevent path traversal outside the configured runs directory.
    if base not in run_dir.parents:
        raise ValueError("Invalid run directory.")

    result_file = run_dir / "results.json"
    if not result_file.is_file():
        raise FileNotFoundError(f"No results.json found for run_id '{safe_id}'.")

    with result_file.open(encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict) or not isinstance(data.get("tests"), list):
        raise ValueError("Invalid run artifact: expected an object with a tests array.")

    return data, run_dir


def get_failed_tests_service(run_id: str) -> dict[str, Any]:
    data, _ = _load_run(run_id)
    failed = [
        test for test in data["tests"]
        if str(test.get("status", "")).lower() == "failed"
    ]
    return {
        "run_id": run_id,
        "total_tests": len(data["tests"]),
        "failed_count": len(failed),
        "failed_tests": failed,
    }


def _trace_path_for_test(run_dir: Path, test_name: str) -> Path:
    data_file = run_dir / "results.json"
    with data_file.open(encoding="utf-8") as file:
        data = json.load(file)

    matches = [
        test for test in data["tests"]
        if test.get("name") == test_name and test.get("status") == "failed"
    ]
    if not matches:
        raise LookupError(f"No failed test named '{test_name}' was found in this run.")

    relative = matches[0].get("trace_path")
    if not relative:
        raise FileNotFoundError(f"No trace_path is configured for '{test_name}'.")

    trace_path = (run_dir / relative).resolve()
    if run_dir.resolve() not in trace_path.parents:
        raise ValueError("Trace path points outside the run artifact directory.")
    if not trace_path.is_file():
        raise FileNotFoundError(f"Trace archive not found: {relative}")
    return trace_path


def _read_trace_events(trace_path: Path) -> list[dict[str, Any]]:
    """Read Playwright's newline-delimited trace events without returning the whole ZIP."""
    events: list[dict[str, Any]] = []
    with zipfile.ZipFile(trace_path) as archive:
        candidates = [name for name in archive.namelist() if name.endswith(".trace")]
        if not candidates:
            return []

        # Playwright traces commonly contain test.trace and/or a context trace.
        for name in candidates:
            raw = archive.read(name).decode("utf-8", errors="replace")
            for line in raw.splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(event, dict):
                    event_type = str(event.get("type", "")).lower()
                    if event_type in {"action", "before", "after", "event", "console", "error"}:
                        events.append(event)
                if len(events) >= MAX_TRACE_EVENTS:
                    return events
    return events


def fetch_playwright_trace_service(test_name: str, run_id: str) -> dict[str, Any]:
    _, run_dir = _load_run(run_id)
    trace_path = _trace_path_for_test(run_dir, test_name)
    events = _read_trace_events(trace_path)

    # Keep the payload focused. Do not expose arbitrary file contents or the ZIP itself.
    compact_events = []
    for event in events:
        compact_events.append({
            key: event.get(key)
            for key in ("type", "apiName", "title", "method", "url", "error", "time")
            if event.get(key) is not None
        })

    return {
        "run_id": run_id,
        "test_name": test_name,
        "trace_file": trace_path.name,
        "event_count_returned": len(compact_events),
        "events": compact_events,
        "trace_viewer_command": f"playwright show-trace {trace_path.as_posix()}",
        "note": "Trace events are evidence; inspect the full archive in Playwright Trace Viewer when needed.",
    }


def get_pr_diff_service(pr_number: int) -> dict[str, Any]:
    if pr_number <= 0:
        raise ValueError("pr_number must be a positive integer.")

    repository = github_repository()
    token = github_token()
    if not repository or "/" not in repository:
        raise RuntimeError("Set GITHUB_REPOSITORY as owner/repository.")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required to query private or public PR metadata.")

    url = f"https://api.github.com/repos/{repository}/pulls/{pr_number}/files"
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": f"Bearer {token}",
    }

    with httpx.Client(timeout=20.0) as client:
        response = client.get(url, headers=headers, params={"per_page": 100})
        response.raise_for_status()
        files = response.json()

    if not isinstance(files, list):
        raise ValueError("Unexpected GitHub API response.")

    changed_files = []
    for item in files:
        patch = item.get("patch", "")
        changed_files.append({
            "filename": item.get("filename"),
            "status": item.get("status"),
            "additions": item.get("additions"),
            "deletions": item.get("deletions"),
            "patch": patch[:MAX_PATCH_CHARS] if isinstance(patch, str) else None,
            "patch_truncated": isinstance(patch, str) and len(patch) > MAX_PATCH_CHARS,
        })

    return {
        "repository": repository,
        "pr_number": pr_number,
        "changed_file_count": len(changed_files),
        "files": changed_files,
        "note": "Binary files and oversized diffs may not include a textual patch.",
    }


def classify_flakiness_service(test_history: list[dict[str, str]]) -> dict[str, Any]:
    if not test_history:
        raise ValueError("test_history cannot be empty.")

    statuses = []
    for item in test_history:
        status = str(item.get("status", "")).lower()
        if status not in VALID_STATUSES:
            raise ValueError(f"Unsupported status '{status}'. Use passed, failed or skipped.")
        statuses.append(status)

    executed = [status for status in statuses if status != "skipped"]
    if not executed:
        return {
            "classification": "insufficient_data",
            "confidence": "low",
            "reason": "No executed test outcomes were provided.",
            "pass_rate": None,
            "failure_rate": None,
            "alternations": 0,
            "recommendation": "Collect executed outcomes before classifying this test.",
        }

    failures = executed.count("failed")
    passes = executed.count("passed")
    alternations = sum(
        1 for previous, current in zip(executed, executed[1:])
        if previous != current
    )
    failure_rate = failures / len(executed)
    pass_rate = passes / len(executed)

    if failures == 0:
        classification = "stable_passing"
        confidence = "medium" if len(executed) >= 5 else "low"
        reason = "No failures were observed in the supplied history."
        recommendation = "Keep monitoring; this sample does not show instability."
    elif passes == 0:
        classification = "consistently_failing"
        confidence = "medium" if len(executed) >= 5 else "low"
        reason = "Every executed outcome failed; this looks more like a persistent failure than flakiness."
        recommendation = "Investigate the latest code, environment and dependency changes."
    elif alternations >= 2 and len(executed) >= 4:
        classification = "likely_flaky"
        confidence = "medium" if len(executed) >= 6 else "low"
        reason = "The history alternates between passed and failed outcomes."
        recommendation = "Inspect timing, shared state, test data, network dependencies and retries."
    else:
        classification = "inconclusive"
        confidence = "low"
        reason = "The sample contains both passes and failures but not enough evidence of a repeatable pattern."
        recommendation = "Collect more runs and compare environment, retries and failure signatures."

    return {
        "classification": classification,
        "confidence": confidence,
        "sample_size": len(executed),
        "passed": passes,
        "failed": failures,
        "pass_rate": round(pass_rate, 3),
        "failure_rate": round(failure_rate, 3),
        "alternations": alternations,
        "reason": reason,
        "recommendation": recommendation,
        "method": "Heuristic based on outcome alternation and observed failure rate; not an ML prediction.",
    }
