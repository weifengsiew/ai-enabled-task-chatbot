"""Load Meow's version-controlled application configuration."""

import os
import tomllib
from pathlib import Path
from typing import cast

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = PROJECT_ROOT / "config" / "app.toml"

with CONFIG_FILE.open("rb") as config_file:
    _CONFIG = tomllib.load(config_file)


def _project_path(value: str) -> Path:
    """Resolve a configured resource path from the project root."""
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def data_directory() -> Path:
    """Return the configured data directory with its environment override."""
    configured = cast(str, _CONFIG["storage"]["data_directory"])
    return Path(os.environ.get("MEOW_DATA_DIR") or configured)


PROMPT_FILES = tuple(
    _project_path(path) for path in cast(list[str], _CONFIG["llm"]["prompt_files"])
)
LLM_HISTORY_MESSAGE_LIMIT = cast(int, _CONFIG["llm"]["history_message_limit"])
LLM_TOOL_ROUND_LIMIT = cast(int, _CONFIG["llm"]["tool_round_limit"])

USERNAME_MIN_LENGTH = cast(int, _CONFIG["authentication"]["username_min_length"])
USERNAME_MAX_LENGTH = cast(int, _CONFIG["authentication"]["username_max_length"])
PASSWORD_MIN_LENGTH = cast(int, _CONFIG["authentication"]["password_min_length"])

CAT_ASSET_DIRECTORY = _project_path(cast(str, _CONFIG["ui"]["cat_asset_directory"]))
THEME_FILE = _project_path(cast(str, _CONFIG["ui"]["theme_file"]))
SHUTDOWN_DELAY_SECONDS = cast(float, _CONFIG["ui"]["shutdown_delay_seconds"])
