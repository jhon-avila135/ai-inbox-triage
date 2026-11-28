"""Settings read once from the environment."""

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

VALID_EFFORTS = {"low", "medium", "high", "xhigh", "max"}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    database_path: Path
    model: str
    effort: str
    ingest_token: str | None
    use_claude: bool


def load_settings() -> Settings:
    effort = os.getenv("CLAUDE_EFFORT", "low")
    if effort not in VALID_EFFORTS:
        raise ValueError(f"CLAUDE_EFFORT must be one of {sorted(VALID_EFFORTS)}, got {effort!r}")

    # Claude is used whenever credentials exist; otherwise a rule-based triager runs for free.
    has_credentials = bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))
    force_demo = os.getenv("DEMO_MODE", "").lower() in {"1", "true", "yes"}

    return Settings(
        data_dir=Path(os.getenv("DATA_DIR", PROJECT_ROOT / "data")),
        database_path=Path(os.getenv("DATABASE_PATH", PROJECT_ROOT / "inbox.db")),
        model=os.getenv("CLAUDE_MODEL", "claude-opus-5-5"),
        effort=effort,
        ingest_token=os.getenv("INGEST_TOKEN") or None,
        use_claude=has_credentials and not force_demo,
    )
