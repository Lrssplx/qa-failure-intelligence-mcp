from pathlib import Path
import os

from dotenv import load_dotenv

load_dotenv()


def artifacts_dir() -> Path:
    """Resolve and create the configured artifact directory."""
    configured = os.getenv("QA_ARTIFACTS_DIR", "artifacts")
    path = Path(configured).expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def github_repository() -> str:
    return os.getenv("GITHUB_REPOSITORY", "").strip()


def github_token() -> str:
    return os.getenv("GITHUB_TOKEN", "").strip()
