import json
from pathlib import Path

import pytest

from qa_failure_intelligence import services


@pytest.fixture
def artifact_root(tmp_path, monkeypatch):
    run_dir = tmp_path / "runs" / "run-1001"
    run_dir.mkdir(parents=True)
    results = {
        "run_id": "run-1001",
        "tests": [
            {
                "name": "test_login_with_valid_credentials",
                "status": "failed",
                "error": "Expected 200, received 500",
                "trace_path": "traces/login-trace.zip",
            },
            {
                "name": "test_homepage_loads",
                "status": "passed",
            },
        ],
    }
    (run_dir / "results.json").write_text(json.dumps(results), encoding="utf-8")
    trace_dir = run_dir / "traces"
    trace_dir.mkdir()
    import zipfile
    with zipfile.ZipFile(trace_dir / "login-trace.zip", "w") as archive:
        archive.writestr(
            "test.trace",
            '{"type":"before","apiName":"page.goto","url":"https://example.test/login"}\n'
            '{"type":"after","apiName":"expect.toHaveURL","title":"Expected dashboard"}\n',
        )
    monkeypatch.setattr(services, "artifacts_dir", lambda: tmp_path)
    return tmp_path


def test_get_failed_tests_returns_only_failures(artifact_root):
    result = services.get_failed_tests_service("run-1001")
    assert result["failed_count"] == 1
    assert result["failed_tests"][0]["name"] == "test_login_with_valid_credentials"


def test_fetch_playwright_trace_returns_compact_events(artifact_root):
    result = services.fetch_playwright_trace_service(
        "test_login_with_valid_credentials", "run-1001"
    )
    assert result["event_count_returned"] == 2
    assert result["events"][0]["apiName"] == "page.goto"


def test_run_id_rejects_path_traversal():
    with pytest.raises(ValueError):
        services.get_failed_tests_service("../secrets")


def test_classify_flakiness_detects_alternating_history():
    history = [
        {"run_id": "1", "status": "passed"},
        {"run_id": "2", "status": "failed"},
        {"run_id": "3", "status": "passed"},
        {"run_id": "4", "status": "failed"},
    ]
    result = services.classify_flakiness_service(history)
    assert result["classification"] == "likely_flaky"
    assert result["alternations"] == 3


def test_classify_flakiness_flags_consistent_failure():
    history = [{"run_id": str(i), "status": "failed"} for i in range(5)]
    result = services.classify_flakiness_service(history)
    assert result["classification"] == "consistently_failing"
