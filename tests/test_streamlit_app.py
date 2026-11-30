"""Tests for Meow's Streamlit application helpers."""

from datetime import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from openai import OpenAIError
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


def test_task_search_matches_supported_attributes() -> None:
    """Search matching supports task text and task metadata."""
    _run_command("alice", "todo buy groceries")
    task = next(iter(Tasks("alice")))

    assert _task_matches(task, "groceries", "description")
    assert _task_matches(task, "todo", "type")
    assert not _task_matches(task, "deadline", "type")


def test_todo_date_is_parsed_and_persisted() -> None:
    """Todo creation stores and displays its selected date."""
    response = _run_command("alice", "todo submit report /on 2026-10-10")

    assert "(on: Oct 10 2026)" in response
    task = next(iter(Tasks("alice")))
    task_fields = cast(Any, task)
    loaded_fields = cast(Any, next(iter(Tasks("alice"))))
    assert task_fields.due_date.isoformat() == "2026-10-10"
    assert loaded_fields.due_date == task_fields.due_date


def test_deadline_due_alias_is_accepted() -> None:
    """Copied AI suggestions using /due remain executable."""
    response = _run_command("alice", "deadline biology assignment /due 2026-01-25")

    assert response.startswith("Added:")
    assert "Jan 25 2026" in response


def test_streamlit_recurrence_rule_uses_selected_day_and_time() -> None:
    """Recurring creation stores the selected weekday and time."""
    rule = _recurrence_rule("Wednesday", time(21, 0))
    response = _run_command("alice", f"recurring exercise /every {rule}")

    assert "every: Wednesday at 21:00" in response
    task = next(iter(Tasks("alice")))
    assert cast(Any, task).recurrence_rule == "Wednesday at 21:00"


def test_llm_reports_missing_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """AI assistance explains how to configure the endpoint."""
    monkeypatch.delenv("MEOW_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("MEOW_LLM_API_KEY", raising=False)
    monkeypatch.delenv("MEOW_LLM_MODEL", raising=False)

    response = task_assistant.ask_task_assistant("alice", "What should I do next?")

    assert isinstance(response, str)
    assert "MEOW_LLM_BASE_URL" in response


def test_llm_configuration_ignores_obsolete_api_style(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The configured endpoint determines its own OpenAI-compatible provider."""
    monkeypatch.setenv("MEOW_LLM_API_STYLE", "unused")
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")

    assert task_assistant.llm_configuration_error() is None


def test_llm_advertises_read_tools_and_uses_configured_openai_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AI assistance advertises tools without placing tasks in the prompt."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "FW-DeepSeek-V4.1-Flash")
    monkeypatch.delenv("MEOW_LLM_REASONING_EFFORT", raising=False)
    monkeypatch.setattr(
        task_assistant,
        "TASK_ASSISTANT_PROMPT",
        "Prompt loaded from file.",
    )
    monkeypatch.setattr(task_assistant, "LLM_HISTORY_MESSAGE_LIMIT", 1)
    captured: dict[str, Any] = {}

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            captured.update(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(content="Try the deadline first."),
                    )
                ]
            )

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)
    response = task_assistant.ask_task_assistant(
        "alice",
        "What is on my list?",
        (("user", "Older message"), ("assistant", "Latest message")),
    )

    assert response == "Try the deadline first."
    assert captured["base_url"] == "https://example.test/v1"
    assert captured["model"] == "FW-DeepSeek-V4.1-Flash"
    assert "max_retries" not in captured
    assert "timeout" not in captured
    assert "reasoning_effort" not in captured
    system_message = captured["messages"][0]["content"]
    assert system_message == "Prompt loaded from file."
    assert captured["messages"][1] == {
        "role": "assistant",
        "content": "Latest message",
    }
    assert captured["messages"][2] == {
        "role": "user",
        "content": "What is on my list?",
    }
    assert [tool["function"]["name"] for tool in captured["tools"]] == [
        "list_tasks",
        "find_tasks",
        "create_todo",
    ]


def test_llm_runs_list_tasks_for_authenticated_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A requested list tool returns only the authenticated user's tasks."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")
    calls: list[dict[str, Any]] = []

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            calls.append(kwargs)
            if len(calls) == 1:
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            finish_reason="tool_calls",
                            message=SimpleNamespace(
                                content=None,
                                tool_calls=[
                                    SimpleNamespace(
                                        id="call-list",
                                        function=SimpleNamespace(
                                            name="list_tasks", arguments="{}"
                                        ),
                                    )
                                ],
                            ),
                        )
                    ]
                )
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(
                            content="You have one grocery task.", tool_calls=None
                        ),
                    )
                ]
            )

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)
    _run_command("alice", "todo buy groceries")
    _run_command("bob", "todo private bob task")

    response = task_assistant.ask_task_assistant("alice", "What is on my list?")

    assert response == "You have one grocery task."
    tool_result = calls[1]["messages"][-1]
    assert tool_result["role"] == "tool"
    assert tool_result["tool_call_id"] == "call-list"
    assert "buy groceries" in tool_result["content"]
    assert "private bob task" not in tool_result["content"]


def test_llm_runs_find_tasks_with_validated_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A requested find tool returns matching task descriptions."""
    _run_command("alice", "todo buy groceries")
    _run_command("alice", "deadline submit report /by 2026-10-10")

    result = task_assistant._execute_tool("find_tasks", '{"query": "REPORT"}', "alice")

    assert result.startswith("#")
    assert "submit report" in result
    assert "buy groceries" not in result


@pytest.mark.parametrize(
    ("name", "arguments", "expected"),
    [
        ("missing_tool", "{}", "there is no tool"),
        ("list_tasks", "not json", "not valid JSON"),
        ("find_tasks", "{}", "missing required argument"),
        ("find_tasks", '{"query": "report", "extra": true}', "unexpected argument"),
        ("find_tasks", '{"query": 7}', "must be a string"),
    ],
)
def test_tool_failures_are_returned_as_readable_messages(
    name: str, arguments: str, expected: str
) -> None:
    """Unknown tools and invalid arguments return errors instead of raising."""
    result = task_assistant._execute_tool(name, arguments, "alice")

    assert result.startswith("ERROR:")
    assert expected in result


def test_llm_stops_after_tool_round_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """The harness stops an agent that keeps requesting tools."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")
    call_count = 0

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            nonlocal call_count
            call_count += 1
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="tool_calls",
                        message=SimpleNamespace(
                            content=None,
                            tool_calls=[
                                SimpleNamespace(
                                    id=f"call-{call_count}",
                                    function=SimpleNamespace(
                                        name="list_tasks", arguments="{}"
                                    ),
                                )
                            ],
                        ),
                    )
                ]
            )

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)

    response = task_assistant.ask_task_assistant("alice", "Keep checking my list.")

    assert response == "The task assistant reached its tool-call limit."
    assert call_count == task_assistant.LLM_TOOL_ROUND_LIMIT + 1


def test_reasoning_effort_is_sent_on_initial_and_resumed_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Configured reasoning effort is included before and after write approval."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "gpt-6-luna")
    monkeypatch.setenv("MEOW_LLM_REASONING_EFFORT", "none")
    requests: list[dict[str, Any]] = []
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
                        message=SimpleNamespace(content="Created.", tool_calls=None),
                    )
                ]
            ),
        ]
    )

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            requests.append(kwargs)
            return next(responses)

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)

    pending = task_assistant.ask_task_assistant("alice", "Add buy milk.")
    assert isinstance(pending, task_assistant.PendingAction)
    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "Created."
    assert len(requests) == 2
    assert all(request["reasoning_effort"] == "none" for request in requests)


def test_provider_error_is_logged_while_ui_response_stays_sanitized(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Provider details reach terminal logs but not the user-facing response."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "secret-test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "gpt-6-luna")

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            raise OpenAIError("reasoning effort must be none")

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)

    response = task_assistant.ask_task_assistant("alice", "What is on my list?")

    assert response == "The task assistant request failed (OpenAIError)."
    assert "reasoning effort must be none" in caplog.text
    assert "secret-test-key" not in caplog.text
    assert "reasoning effort must be none" not in response


def test_create_todo_waits_for_user_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A valid write-tool request does not change storage before approval."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            return SimpleNamespace(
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
                                        arguments=(
                                            '{"description": "buy milk", '
                                            '"due_date": "2026-12-01"}'
                                        ),
                                    ),
                                )
                            ],
                        ),
                    )
                ]
            )

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)

    outcome = task_assistant.ask_task_assistant("alice", "Remind me to buy milk.")

    assert isinstance(outcome, task_assistant.PendingAction)
    assert outcome.confirmation == 'Create todo "buy milk" for 2026-12-01?'
    assert len(Tasks("alice")) == 0


@pytest.mark.parametrize(("approved", "expected_count"), [(True, 1), (False, 0)])
def test_create_todo_respects_user_decision(
    monkeypatch: pytest.MonkeyPatch,
    approved: bool,
    expected_count: int,
) -> None:
    """Only an approved pending todo is saved for the authenticated user."""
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
                            content=(
                                "Todo created."
                                if approved
                                else "Okay, I did not create it."
                            ),
                            tool_calls=None,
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
    pending = task_assistant.ask_task_assistant("alice", "Add buy milk.")
    assert isinstance(pending, task_assistant.PendingAction)

    response = task_assistant.resolve_pending_action("alice", pending, approved)

    assert isinstance(response, str)
    assert len(Tasks("alice")) == expected_count
    assert len(Tasks("bob")) == 0
    if approved:
        task = next(iter(Tasks("alice")))
        assert task.description == "buy milk"


def test_approved_create_todo_cannot_be_replayed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Resolving the same pending action twice cannot create a duplicate todo."""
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
                        message=SimpleNamespace(content="Created.", tool_calls=None),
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
    pending = task_assistant.ask_task_assistant("alice", "Add buy milk.")
    assert isinstance(pending, task_assistant.PendingAction)

    task_assistant.resolve_pending_action("alice", pending, True)
    replay_response = task_assistant.resolve_pending_action("alice", pending, True)

    assert replay_response == "This task action was already handled."
    assert len(Tasks("alice")) == 1


def test_pending_create_todo_cannot_cross_user_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pending write action remains bound to its authenticated user."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            return SimpleNamespace(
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
            )

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)
    pending = task_assistant.ask_task_assistant("alice", "Add buy milk.")
    assert isinstance(pending, task_assistant.PendingAction)

    response = task_assistant.resolve_pending_action("bob", pending, True)

    assert response == "DENIED: this task action belongs to another user."
    assert len(Tasks("alice")) == 0
    assert len(Tasks("bob")) == 0


def test_invalid_create_todo_date_is_not_offered_for_approval() -> None:
    """Invalid calendar dates are rejected before reaching the approval UI."""
    result = task_assistant._execute_tool(
        "create_todo",
        '{"description": "buy milk", "due_date": "2026-99-01"}',
        "alice",
    )

    assert result.startswith("ERROR:")
    assert "valid date" in result
    assert len(Tasks("alice")) == 0


def test_llm_does_not_return_incomplete_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AI assistance does not present truncated model output as complete."""
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "FW-DeepSeek-V4.1-Flash")

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="length",
                        message=SimpleNamespace(content="Truncated answer"),
                    )
                ]
            )

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)

    response = task_assistant.ask_task_assistant("alice", "What is on my list?")

    assert response == "The task assistant returned an incomplete answer (length)."
    assert "Truncated answer" not in response
