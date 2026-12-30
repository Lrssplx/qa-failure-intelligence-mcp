"""Create small illustrative trace ZIPs for the demo run."""
import json
from pathlib import Path
import zipfile

base = Path("artifacts/runs/run-1001/traces")
base.mkdir(parents=True, exist_ok=True)

samples = {
    "login-trace.zip": [
        {"type": "before", "apiName": "page.goto", "url": "https://example.test/login"},
        {"type": "after", "apiName": "page.fill", "title": "Fill username"},
        {"type": "after", "apiName": "page.click", "title": "Click Sign in"},
        {"type": "event", "method": "response", "url": "https://example.test/api/login"},
        {"type": "error", "error": "Expected dashboard URL, remained on login"},
    ],
    "logout-trace.zip": [
        {"type": "before", "apiName": "page.getByRole", "title": "Locate logout button"},
        {"type": "error", "error": "Timeout 5000ms exceeded"},
    ],
}

for filename, events in samples.items():
    with zipfile.ZipFile(base / filename, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("test.trace", "\n".join(json.dumps(e) for e in events))
