"""Tests for Meow's Streamlit application helpers."""

import json
from datetime import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from streamlit.testing.v1 import AppTest

from meow import task_assistant
from meow.configuration import CAT_ASSET_DIRECTORY
from meow.streamlit_application import (
    CAT_ASSETS,
    CAT_THEME_CSS,
    _authenticate,
    _recurrence_rule,
    _run_command,
    _task_matches,
    _valid_username,
)
from meow.tasks import Tasks
from meow.users import account_file, create_account


@pytest.fixture(autouse=True)
def isolated_data_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate persisted accounts and tasks for each test."""
    monkeypatch.chdir(tmp_path)


def test_configured_user_authentication(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configured users can authenticate through the Streamlit UI."""
    monkeypatch.setenv("MEOW_USERS", "alice:secret")

    assert _authenticate("alice", "secret") is True
    assert _authenticate("alice", "wrong") is False


def test_signup_account_authentication() -> None:
    """Streamlit uses the shared account store for signup-created users."""
    create_account("alice", "secret123")

    assert account_file().exists()
    assert _authenticate("alice", "secret123") is True


@pytest.mark.parametrize("username", ["ab", "has space", "has.dot", ""])
def test_invalid_usernames_are_rejected(username: str) -> None:
    """Signup usernames follow the documented format."""
    assert _valid_username(username) is False


def test_valid_username_is_accepted() -> None:
    """Signup accepts documented usernames."""
    assert _valid_username("meow-user_1") is True


def test_cat_theme_defines_shared_light_and_dark_palette() -> None:
    """The Streamlit theme includes the approved palette and dark-mode support."""
    assert "--meow-ginger: #d97745" in CAT_THEME_CSS
    assert "--meow-sage: #7b9a82" in CAT_THEME_CSS
    assert "prefers-color-scheme: dark" in CAT_THEME_CSS


def test_cat_theme_has_an_illustration_for_each_workflow_and_task_type() -> None:
    """Every themed workflow maps to a local cat illustration asset."""
    assert set(CAT_ASSETS) == {
        "chat",
        "create",
        "search",
        "deadline",
        "recurring",
        "todo",
        "event",
        "close",
    }
    assert all((CAT_ASSET_DIRECTORY / asset).exists() for asset in CAT_ASSETS.values())


def test_streamlit_command_execution_is_user_scoped() -> None:
    """Commands use the authenticated user's task store."""
    response = _run_command("alice", "todo buy groceries")

    assert response.startswith("Added:")
    assert len(Tasks("alice")) == 1
    assert len(Tasks("bob")) == 0


def test_chat_workspace_is_ai_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """The chat workspace sends questions only through Meow AI."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")
    app_file = Path(task_assistant.__file__).with_name("streamlit_application.py")
    app = AppTest.from_file(app_file)
    app.run()
    app.session_state.username = "alice"

    app.run()

    assert [field.label for field in app.text_input] == ["Chat with Meow"]
    assert "Send" in [button.label for button in app.button]
    send = next(button for button in app.button if button.label == "Send")
    assert send.disabled is False
    assert "Submit" not in [button.label for button in app.button]
    assert "Ask Meow AI" not in [button.label for button in app.button]
    assert "🤖 Enable LLM" not in [button.label for button in app.button]


def test_chat_send_is_disabled_when_llm_configuration_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chat explains missing LLM configuration and disables sending."""
    monkeypatch.delenv("MEOW_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("MEOW_LLM_API_KEY", raising=False)
    monkeypatch.delenv("MEOW_LLM_MODEL", raising=False)
    app_file = Path(task_assistant.__file__).with_name("streamlit_application.py")
    app = AppTest.from_file(app_file)
    app.run()
    app.session_state.username = "alice"

    app.run()

    send = next(button for button in app.button if button.label == "Send")
    assert send.disabled is True
    assert "MEOW_LLM_BASE_URL" in app.error[0].value


def test_chat_create_todo_requires_confirmation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The chat UI saves a proposed todo only after its confirmation button."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")
    responses = iter(
        [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="tool_calls",
                        message=SimpleNamespace(
                            content=None,
                            tool_calls=[
                                SimpleNamespace(
                                    id="call-create",
                                    function=SimpleNamespace(
                                        name="create_todo",
                                        arguments='{"description": "buy milk"}',
                                    ),
                                )
                            ],
                        ),
                    )
                ]
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(
                            content="Todo created.", tool_calls=None
                        ),
                    )
                ]
            ),
        ]
    )

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            return next(responses)

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)
    app_file = Path(task_assistant.__file__).with_name("streamlit_application.py")
    app = AppTest.from_file(app_file)
    app.run()
    app.session_state.username = "alice"
    app.run()

    next(field for field in app.text_input if field.label == "Chat with Meow").input(
        "Add buy milk."
    )
    next(button for button in app.button if button.label == "Send").click()
    app.run()

    assert len(Tasks("alice")) == 0
    assert app.warning[0].value == 'Create todo "buy milk"?'

    next(button for button in app.button if button.label == "Confirm").click()
    app.run()

    assert len(Tasks("alice")) == 1
    assert next(iter(Tasks("alice"))).description == "buy milk"


def test_chat_delete_uses_danger_message_and_clears_stale_search_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Confirmed agent deletion uses standard buttons and clears stale UI state."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")
    _run_command("alice", "todo submit report")
    task = next(iter(Tasks("alice")))
    responses = iter(
        [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="tool_calls",
                        message=SimpleNamespace(
                            content=None,
                            tool_calls=[
                                SimpleNamespace(
                                    id="call-delete",
                                    function=SimpleNamespace(
                                        name="delete_task",
                                        arguments=json.dumps({"task_id": task.task_id}),
                                    ),
                                )
                            ],
                        ),
                    )
                ]
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(
                            content="Task deleted.", tool_calls=None
                        ),
                    )
                ]
            ),
        ]
    )

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            return next(responses)

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)
    app_file = Path(task_assistant.__file__).with_name("streamlit_application.py")
    app = AppTest.from_file(app_file)
    app.run()
    app.session_state.username = "alice"
    app.session_state.search_results = [task]
    app.session_state.selected_task_id = task.task_id
    app.run()

    next(field for field in app.text_input if field.label == "Chat with Meow").input(
        "Delete my report task."
    )
    next(button for button in app.button if button.label == "Send").click()
    app.run()

    assert len(Tasks("alice")) == 1
    assert app.error[0].value == (
        'Permanently delete task #1 "submit report"? This cannot be undone.'
    )
    labels = [button.label for button in app.button]
    assert "Confirm" in labels
    assert "Cancel" in labels
    assert "Confirm delete" not in labels

    next(button for button in app.button if button.label == "Confirm").click()
    app.run()

    assert len(Tasks("alice")) == 0
    assert app.session_state.search_results == []
    assert app.session_state.selected_task_id is None


def test_task_search_matches_supported_attributes() -> None:
    """Search matching supports task text and task metadata."""
    _run_command("alice", "todo buy groceries")
    task = next(iter(Tasks("alice")))

    assert _task_matches(task, "groceries", "description")
    assert _task_matches(task, "todo", "type")
    assert not _task_matches(task, "deadline", "type")


def test_streamlit_recurrence_rule_uses_selected_day_and_time() -> None:
    """Recurring creation stores the selected weekday and time."""
    rule = _recurrence_rule("Wednesday", time(21, 0))
    response = _run_command("alice", f"recurring exercise /every {rule}")

    assert "every: Wednesday at 21:00" in response
    task = next(iter(Tasks("alice")))
    assert cast(Any, task).recurrence_rule == "Wednesday at 21:00"
