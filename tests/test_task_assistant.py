"""Focused tests for Meow's task-agent tools and approval flow."""

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from openai import OpenAIError

from meow import task_assistant
from meow.task import TodoTask
from meow.tasks import Tasks


@pytest.fixture(autouse=True)
def configured_isolated_agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate task data and configure a fake-compatible LLM endpoint."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MEOW_LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MEOW_LLM_API_KEY", "test-key")
    monkeypatch.setenv("MEOW_LLM_MODEL", "test-model")


def _tool_response(call_id: str, name: str, arguments: str) -> Any:
    """Return one fake model response containing a tool call."""
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(
                    content=None,
                    tool_calls=[
                        SimpleNamespace(
                            id=call_id,
                            function=SimpleNamespace(name=name, arguments=arguments),
                        )
                    ],
                ),
            )
        ]
    )


def _answer_response(content: str) -> Any:
    """Return one fake final model response."""
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content=content, tool_calls=None),
            )
        ]
    )


def _install_responses(
    monkeypatch: pytest.MonkeyPatch,
    responses: list[Any],
    requests: list[dict[str, Any]] | None = None,
) -> None:
    """Install a fake OpenAI client that returns responses in order."""
    response_iterator = iter(responses)

    class FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            if requests is not None:
                requests.append(kwargs)
            return next(response_iterator)

    class FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_assistant, "OpenAI", FakeClient)


def _save_todo(
    username: str,
    description: str,
    *,
    note: str | None = None,
    done: bool = False,
) -> TodoTask:
    """Save and return one todo for an agent test."""
    task = TodoTask(description, note=note, done=done)
    tasks = Tasks(username)
    tasks.append(task)
    tasks.save()
    return task


def test_task_assistant_prompt_components_are_assembled_in_order() -> None:
    """The configured prompt components form one ordered system prompt."""
    prompt = task_assistant.TASK_ASSISTANT_PROMPT

    role = prompt.index("You are Meow's task assistant.")
    context = prompt.index("Use list_tasks")
    commands = prompt.index("Use create_todo")
    style = prompt.index("Keep answers concise.")

    assert role < context < commands < style


def test_create_recurring_task_waits_for_confirmation_and_persists_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An approved recurring task preserves its weekday and time."""
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-recurring",
                "create_recurring_task",
                json.dumps(
                    {
                        "description": "water the plants",
                        "weekday": "Wednesday",
                        "time": "21:00",
                    }
                ),
            ),
            _answer_response("Recurring task created."),
        ],
    )

    pending = task_assistant.ask_task_assistant("alice", "Water plants every week.")

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.confirmation == (
        'Create recurring task "water the plants" every Wednesday at 21:00?'
    )
    assert len(Tasks("alice")) == 0

    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "Recurring task created."
    task = next(iter(Tasks("alice")))
    assert task.task_type == "recurring"
    assert cast(Any, task).recurrence_rule == "Wednesday at 21:00"


def test_create_recurring_task_accepts_a_weekday_without_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A weekday-only recurrence is offered without an invented time."""
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-recurring",
                "create_recurring_task",
                json.dumps({"description": "water the plants", "weekday": "Wednesday"}),
            )
        ],
    )

    pending = task_assistant.ask_task_assistant("alice", "Water plants Wednesdays.")

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.confirmation == (
        'Create recurring task "water the plants" every Wednesday?'
    )
    assert len(Tasks("alice")) == 0


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        (
            {"description": "water plants", "weekday": "Funday"},
            "weekday must be one of",
        ),
        (
            {
                "description": "water plants",
                "weekday": "Wednesday",
                "time": "25:00",
            },
            "time must be a valid time",
        ),
    ],
)
def test_invalid_recurring_task_arguments_are_rejected_before_approval(
    arguments: dict[str, object], expected: str
) -> None:
    """Invalid recurrence details never reach approval or storage."""
    result = task_assistant._execute_tool(
        "create_recurring_task", json.dumps(arguments), "alice"
    )

    assert result.startswith("ERROR:")
    assert expected in result
    assert len(Tasks("alice")) == 0


def test_find_then_replace_note_waits_for_confirmation_and_persists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The agent can discover a stable ID before replacing that task's note."""
    original = _save_todo("alice", "submit report", note="old note", done=True)
    requests: list[dict[str, Any]] = []
    _install_responses(
        monkeypatch,
        [
            _tool_response("call-find", "find_tasks", json.dumps({"query": "report"})),
            _tool_response(
                "call-note",
                "replace_task_note",
                json.dumps(
                    {"task_id": original.task_id, "note": "include monthly figures"}
                ),
            ),
            _answer_response("Note replaced."),
        ],
        requests,
    )

    pending = task_assistant.ask_task_assistant(
        "alice", "Add a note about monthly figures to my report task."
    )

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.confirmation == (
        'Replace the note on task #1 "submit report" with "include monthly figures"?'
    )
    assert next(iter(Tasks("alice"))).note == "old note"
    find_result = next(
        message
        for message in requests[1]["messages"]
        if message.get("tool_call_id") == "call-find"
    )
    assert "#1: [T][X]submit report" in find_result["content"]

    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "Note replaced."
    updated = next(iter(Tasks("alice")))
    assert updated.description == "submit report"
    assert updated.done is True
    assert updated.note == "include monthly figures"


def test_declined_note_replacement_preserves_existing_note(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Declining a note replacement leaves the task unchanged."""
    task = _save_todo("alice", "submit report", note="old note")
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-note",
                "replace_task_note",
                json.dumps({"task_id": task.task_id, "note": "new note"}),
            ),
            _answer_response("Okay, I kept the existing note."),
        ],
    )

    pending = task_assistant.ask_task_assistant("alice", "Change the report note.")
    assert isinstance(pending, task_assistant.PendingAction)

    response = task_assistant.resolve_pending_action("alice", pending, False)

    assert response == "Okay, I kept the existing note."
    assert next(iter(Tasks("alice"))).note == "old note"


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({"task_id": 0, "note": "new note"}, "task_id must be at least 1"),
        ({"task_id": "1", "note": "new note"}, "task_id must be an integer"),
        ({"task_id": 1, "note": "   "}, "note has an invalid format"),
        ({"task_id": 1, "note": "x" * 1001}, "note is too long"),
        ({"task_id": 99, "note": "new note"}, "no task with id 99"),
    ],
)
def test_invalid_note_replacement_is_rejected_before_approval(
    arguments: dict[str, object], expected: str
) -> None:
    """Invalid note updates never reach approval or storage."""
    _save_todo("alice", "submit report", note="old note")

    result = task_assistant._execute_tool(
        "replace_task_note", json.dumps(arguments), "alice"
    )

    assert result.startswith("ERROR:")
    assert expected in result
    assert next(iter(Tasks("alice"))).note == "old note"


def test_note_replacement_fails_safely_if_task_disappears_before_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Approval rechecks task existence before changing a stale proposal."""
    task = _save_todo("alice", "submit report", note="old note")
    requests: list[dict[str, Any]] = []
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-note",
                "replace_task_note",
                json.dumps({"task_id": task.task_id, "note": "new note"}),
            ),
            _answer_response("I could not update that task."),
        ],
        requests,
    )
    pending = task_assistant.ask_task_assistant("alice", "Change the report note.")
    assert isinstance(pending, task_assistant.PendingAction)

    tasks = Tasks("alice")
    tasks.pop(0)
    tasks.save()
    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "I could not update that task."
    assert "ERROR: no task with id 1" in requests[1]["messages"][-1]["content"]
    assert len(Tasks("alice")) == 0


def test_find_then_mark_task_waits_for_confirmation_and_persists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The agent can find a task before proposing its completion change."""
    task = _save_todo("alice", "submit report", note="keep this note")
    _install_responses(
        monkeypatch,
        [
            _tool_response("call-find", "find_tasks", json.dumps({"query": "report"})),
            _tool_response(
                "call-complete",
                "mark_task",
                json.dumps({"task_id": task.task_id}),
            ),
            _answer_response("Task completed."),
        ],
    )

    pending = task_assistant.ask_task_assistant("alice", "Complete my report task.")

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.confirmation == 'Mark task #1 "submit report" as complete?'
    assert next(iter(Tasks("alice"))).done is False

    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "Task completed."
    updated = next(iter(Tasks("alice")))
    assert updated.done is True
    assert updated.note == "keep this note"


def test_unmark_task_can_reopen_a_completed_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An approved completion change can mark a completed task incomplete."""
    task = _save_todo("alice", "submit report", done=True)
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-complete",
                "unmark_task",
                json.dumps({"task_id": task.task_id}),
            ),
            _answer_response("Task reopened."),
        ],
    )

    pending = task_assistant.ask_task_assistant("alice", "Reopen my report task.")

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.confirmation == 'Mark task #1 "submit report" as incomplete?'
    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "Task reopened."
    assert next(iter(Tasks("alice"))).done is False


def test_declined_mark_task_preserves_current_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Declining completion keeps the existing state unchanged."""
    task = _save_todo("alice", "submit report")
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-complete",
                "mark_task",
                json.dumps({"task_id": task.task_id}),
            ),
            _answer_response("Okay, I left it incomplete."),
        ],
    )
    pending = task_assistant.ask_task_assistant("alice", "Complete my report task.")
    assert isinstance(pending, task_assistant.PendingAction)

    response = task_assistant.resolve_pending_action("alice", pending, False)

    assert response == "Okay, I left it incomplete."
    assert next(iter(Tasks("alice"))).done is False


@pytest.mark.parametrize(
    ("tool_name", "arguments", "expected"),
    [
        ("mark_task", {"task_id": 0}, "task_id must be at least 1"),
        ("mark_task", {"task_id": 99}, "no task with id 99"),
        ("unmark_task", {"task_id": 1}, "task is already incomplete"),
        (
            "mark_task",
            {"task_id": 1, "completed": True},
            "unexpected argument: completed",
        ),
    ],
)
def test_invalid_mark_or_unmark_is_rejected_before_approval(
    tool_name: str, arguments: dict[str, object], expected: str
) -> None:
    """Invalid or redundant completion changes never reach approval."""
    _save_todo("alice", "submit report")

    result = task_assistant._execute_tool(tool_name, json.dumps(arguments), "alice")

    assert result.startswith("ERROR:")
    assert expected in result
    assert next(iter(Tasks("alice"))).done is False


def test_mark_task_fails_if_state_changes_before_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Approval rechecks the current completion state before writing."""
    task = _save_todo("alice", "submit report")
    requests: list[dict[str, Any]] = []
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-complete",
                "mark_task",
                json.dumps({"task_id": task.task_id}),
            ),
            _answer_response("That task was already complete."),
        ],
        requests,
    )
    pending = task_assistant.ask_task_assistant("alice", "Complete my report task.")
    assert isinstance(pending, task_assistant.PendingAction)

    tasks = Tasks("alice")
    next(iter(tasks)).done = True
    tasks.save()
    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "That task was already complete."
    assert "ERROR: task is already complete" in requests[1]["messages"][-1]["content"]


def test_find_then_delete_waits_for_confirmation_and_preserves_other_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Approved deletion removes only its stable-ID target."""
    first = _save_todo("alice", "submit report", note="remove me")
    second = _save_todo("alice", "buy groceries", note="keep me")
    _install_responses(
        monkeypatch,
        [
            _tool_response("call-find", "find_tasks", json.dumps({"query": "report"})),
            _tool_response(
                "call-delete",
                "delete_task",
                json.dumps({"task_id": first.task_id}),
            ),
            _answer_response("Task deleted."),
        ],
    )

    pending = task_assistant.ask_task_assistant("alice", "Delete my report task.")

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.destructive is True
    assert pending.confirmation == (
        'Permanently delete task #1 "submit report"? This cannot be undone.'
    )
    assert len(Tasks("alice")) == 2

    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "Task deleted."
    remaining = list(Tasks("alice"))
    assert len(remaining) == 1
    assert remaining[0].task_id == second.task_id == 2
    assert remaining[0].description == "buy groceries"
    assert remaining[0].note == "keep me"


def test_declined_delete_preserves_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Declining destructive confirmation leaves the task stored."""
    task = _save_todo("alice", "submit report")
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-delete", "delete_task", json.dumps({"task_id": task.task_id})
            ),
            _answer_response("Okay, I kept the task."),
        ],
    )
    pending = task_assistant.ask_task_assistant("alice", "Delete my report task.")
    assert isinstance(pending, task_assistant.PendingAction)

    response = task_assistant.resolve_pending_action("alice", pending, False)

    assert response == "Okay, I kept the task."
    assert len(Tasks("alice")) == 1


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({"task_id": 0}, "task_id must be at least 1"),
        ({"task_id": "1"}, "task_id must be an integer"),
        ({"task_id": 99}, "no task with id 99"),
    ],
)
def test_invalid_delete_is_rejected_before_confirmation(
    arguments: dict[str, object], expected: str
) -> None:
    """Invalid deletion targets never reach destructive confirmation."""
    _save_todo("alice", "submit report")

    result = task_assistant._execute_tool("delete_task", json.dumps(arguments), "alice")

    assert result.startswith("ERROR:")
    assert expected in result
    assert len(Tasks("alice")) == 1


def test_delete_fails_safely_if_task_disappears_before_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Approval rechecks task existence before executing stale deletion."""
    task = _save_todo("alice", "submit report")
    requests: list[dict[str, Any]] = []
    _install_responses(
        monkeypatch,
        [
            _tool_response(
                "call-delete", "delete_task", json.dumps({"task_id": task.task_id})
            ),
            _answer_response("That task no longer exists."),
        ],
        requests,
    )
    pending = task_assistant.ask_task_assistant("alice", "Delete my report task.")
    assert isinstance(pending, task_assistant.PendingAction)

    tasks = Tasks("alice")
    tasks.pop(0)
    tasks.save()
    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "That task no longer exists."
    assert "ERROR: no task with id 1" in requests[1]["messages"][-1]["content"]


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
    assert system_message == (
        "Prompt loaded from file.\n\nToday is "
        f"{datetime.now(UTC).astimezone().date().isoformat()}."
    )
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
        "create_deadline",
        "create_event",
        "create_recurring_task",
        "replace_task_note",
        "mark_task",
        "unmark_task",
        "delete_task",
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
    _save_todo("alice", "buy groceries")
    _save_todo("bob", "private bob task")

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
    _save_todo("alice", "buy groceries")
    _save_todo("alice", "submit report")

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


def test_create_deadline_waits_for_confirmation_and_persists_timing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An approved deadline preserves its proposed date and time."""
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
                                    id="call-deadline",
                                    function=SimpleNamespace(
                                        name="create_deadline",
                                        arguments=(
                                            '{"description": "submit report", '
                                            '"due_date": "2026-12-15", '
                                            '"due_time": "17:00"}'
                                        ),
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
                            content="Deadline created.", tool_calls=None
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

    pending = task_assistant.ask_task_assistant("alice", "Submit report by 5pm.")

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.confirmation == (
        'Create deadline "submit report" due 2026-12-15 at 17:00?'
    )
    assert len(Tasks("alice")) == 0

    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "Deadline created."
    task = next(iter(Tasks("alice")))
    assert task.task_type == "deadline"
    assert cast(Any, task).due_datetime.isoformat() == "2026-12-15T17:00:00+00:00"


def test_create_deadline_accepts_a_date_without_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A date-only deadline is offered for confirmation without a time."""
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
                                    id="call-deadline",
                                    function=SimpleNamespace(
                                        name="create_deadline",
                                        arguments=(
                                            '{"description": "submit report", '
                                            '"due_date": "2026-12-15"}'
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

    pending = task_assistant.ask_task_assistant("alice", "Submit report by Dec 15.")

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.confirmation == 'Create deadline "submit report" due 2026-12-15?'
    assert len(Tasks("alice")) == 0


def test_create_event_waits_for_confirmation_and_persists_timing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An approved event preserves its proposed start and end."""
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
                                    id="call-event",
                                    function=SimpleNamespace(
                                        name="create_event",
                                        arguments=(
                                            '{"description": "team meeting", '
                                            '"start_at": "2026-12-15T09:00", '
                                            '"end_at": "2026-12-15T10:00"}'
                                        ),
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
                            content="Event created.", tool_calls=None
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

    pending = task_assistant.ask_task_assistant("alice", "Schedule a team meeting.")

    assert isinstance(pending, task_assistant.PendingAction)
    assert pending.confirmation == (
        'Create event "team meeting" from 2026-12-15 09:00 to 2026-12-15 10:00?'
    )
    assert len(Tasks("alice")) == 0

    response = task_assistant.resolve_pending_action("alice", pending, True)

    assert response == "Event created."
    task = next(iter(Tasks("alice")))
    assert task.task_type == "event"
    assert cast(Any, task).start_datetime.isoformat() == "2026-12-15T09:00:00+00:00"
    assert cast(Any, task).end_datetime.isoformat() == "2026-12-15T10:00:00+00:00"


@pytest.mark.parametrize(
    ("tool_name", "arguments", "expected"),
    [
        (
            "create_deadline",
            '{"description": "report", "due_date": "2026-02-30"}',
            "valid date",
        ),
        (
            "create_deadline",
            (
                '{"description": "report", "due_date": "2026-12-15", '
                '"due_time": "25:00"}'
            ),
            "valid time",
        ),
        (
            "create_event",
            (
                '{"description": "meeting", "start_at": "2026-12-15T25:00", '
                '"end_at": "2026-12-15T26:00"}'
            ),
            "valid local date and time",
        ),
        (
            "create_event",
            (
                '{"description": "meeting", "start_at": "2026-12-15T10:00", '
                '"end_at": "2026-12-15T09:00"}'
            ),
            "end_at must be later than start_at",
        ),
        (
            "create_event",
            (
                '{"description": "meeting", "start_at": "2026-12-15T10:00", '
                '"end_at": "2026-12-15T10:00"}'
            ),
            "end_at must be later than start_at",
        ),
    ],
)
def test_invalid_scheduled_task_arguments_are_rejected_before_approval(
    tool_name: str, arguments: str, expected: str
) -> None:
    """Invalid scheduled-task timing never reaches approval or storage."""
    result = task_assistant._execute_tool(tool_name, arguments, "alice")

    assert result.startswith("ERROR:")
    assert expected in result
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
