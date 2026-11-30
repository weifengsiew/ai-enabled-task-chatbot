"""Tests for version-controlled application configuration."""

from pathlib import Path

import pytest

from meow import configuration, task_assistant


def test_application_configuration_loads_versioned_defaults() -> None:
    """Application settings load from config/app.toml."""
    assert configuration.data_directory() == Path("data")
    assert configuration.LLM_HISTORY_MESSAGE_LIMIT == 8
    assert configuration.LLM_TOOL_ROUND_LIMIT == 3
    assert configuration.USERNAME_MIN_LENGTH == 3
    assert configuration.USERNAME_MAX_LENGTH == 32
    assert configuration.PASSWORD_MIN_LENGTH == 8
    assert configuration.SHUTDOWN_DELAY_SECONDS == 0.5
    assert [path.name for path in configuration.PROMPT_FILES] == [
        "01_role.txt",
        "02_context_rules.txt",
        "03_command_rules.txt",
        "04_response_style.txt",
    ]
    assert configuration.CAT_ASSET_DIRECTORY.name == "cats"
    assert configuration.THEME_FILE.name == "theme.css"


def test_task_assistant_prompt_components_are_assembled_in_order() -> None:
    """The configured prompt components form one ordered system prompt."""
    prompt = task_assistant.TASK_ASSISTANT_PROMPT

    role = prompt.index("You are Meow's task assistant.")
    context = prompt.index("Use list_tasks")
    commands = prompt.index("Use create_todo")
    style = prompt.index("Keep answers concise.")

    assert role < context < commands < style


def test_environment_overrides_data_directory(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Deployment storage can be redirected without editing committed config."""
    monkeypatch.setenv("MEOW_DATA_DIR", str(tmp_path))

    assert configuration.data_directory() == tmp_path
