"""Command-line session tests using monkeypatch and capsys directly."""

import builtins
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from meow.command_line_interface import chat
from meow.read_task_commands import (
    CommandDeadline,
    CommandDelete,
    CommandEvent,
    CommandFind,
    CommandList,
    CommandMark,
    CommandNote,
    CommandRecurring,
    CommandToDo,
    CommandUnmark,
)
from meow.task import DeadlineTask, EventTask, RecurringTask, TodoTask
from meow.tasks import Tasks


@pytest.fixture(autouse=True)
def isolated_data_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate the app's relative data path in a temporary working directory."""
    monkeypatch.chdir(tmp_path)


def run_session(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], *commands: str
) -> str:
    """Supply console commands, run the chat loop, and return captured output."""
    entries = iter(commands)
    monkeypatch.setattr(builtins, "input", lambda _prompt="": next(entries))
    chat()
    return capsys.readouterr().out


def assert_session(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    steps: list[tuple[str, str]],
) -> None:
    """Run command/output pairs and check the complete output; may save tasks."""
    output = run_session(
        monkeypatch,
        capsys,
        *(command for command, _ in steps),
        "bye",
    )
    assert output == "".join(expected for _, expected in steps)


def test_adding_and_listing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify adding and listing each task kind."""
    steps = [
        # adding todo
        ("todo read paper", "Added:\n[T][ ]read paper\n"),
        # adding deadline with date only
        (
            "deadline renew licence /by 2026-03-01",
            "Added:\n[D][ ]renew licence (by: Mar 01 2026)\n",
        ),
        # adding deadline with date and time
        (
            "deadline submit Paper /by 2026-03-01 1800",
            "Added:\n[D][ ]submit Paper (by: Mar 01 2026, 6pm)\n",
        ),
        # adding event
        (
            "event meeting /from 2026-03-01 0900 /to 2026-03-01 1000",
            "Added:\n[E][ ]meeting (from: 2026-03-01 09:00 to: 2026-03-01 10:00)\n",
        ),
        # adding recurring
        (
            "recurring water plants /every sunday",
            "Added:\n[R][ ]water plants (every: sunday)\n",
        ),
        # listing
        (
            "list",
            (
                "1. [T][ ]read paper\n"
                "2. [D][ ]renew licence (by: Mar 01 2026)\n"
                "3. [D][ ]submit Paper (by: Mar 01 2026, 6pm)\n"
                "4. [E][ ]meeting (from: 2026-03-01 09:00 to: 2026-03-01 10:00)\n"
                "5. [R][ ]water plants (every: sunday)\n"
                "That's 5 on your plate.\n"
            ),
        ),
    ]

    assert_session(monkeypatch, capsys, steps)


def test_list_command_executes_before_cli_formatting() -> None:
    """Listing returns tasks once and formats that result for the CLI."""
    tasks = Tasks()
    task = TodoTask("read paper")
    tasks.append(task)
    command = CommandList()

    result = command.execute_command(tasks)

    assert result == (task,)
    assert command.format_for_cli(result) == (
        "1. [T][ ]read paper\nThat's 1 on your plate."
    )
    assert command.format_for_agent(result) == "#1: [T][ ]read paper"

    empty_result = command.execute_command(Tasks("empty-user"))
    assert command.format_for_agent(empty_result) == "The user has no saved tasks."


def test_find_command_executes_before_interface_formatting() -> None:
    """Finding returns matches once and formats them for each interface."""
    tasks = Tasks()
    matching = TodoTask("Submit Paper")
    tasks.append(matching)
    tasks.append(TodoTask("buy groceries", note="paper receipt"))
    command = CommandFind("paper")

    result = command.execute_command(tasks)

    assert result == (matching,)
    assert command.format_for_cli(result) == "1. [T][ ]Submit Paper"
    assert command.format_for_agent(result) == "#1: [T][ ]Submit Paper"

    no_matches = CommandFind("missing")
    empty_result = no_matches.execute_command(tasks)
    expected = 'No tasks found matching "missing".'
    assert no_matches.format_for_cli(empty_result) == expected
    assert no_matches.format_for_agent(empty_result) == expected


def test_todo_command_executes_before_interface_formatting() -> None:
    """Todo creation returns one persisted task for interface formatting."""
    command = CommandToDo("submit report", date(2026, 10, 10))
    tasks = Tasks()

    result = command.execute_command(tasks)

    assert isinstance(result, TodoTask)
    assert result is next(iter(tasks))
    assert result.due_date == date(2026, 10, 10)
    loaded = next(iter(Tasks()))
    assert isinstance(loaded, TodoTask)
    assert loaded.due_date == result.due_date
    expected = "Added:\n[T][ ]submit report (on: Oct 10 2026)"
    assert command.format_for_cli(result) == expected
    assert command.format_for_agent(result) == expected


@pytest.mark.parametrize(
    ("command", "expected_type"),
    [
        (
            CommandDeadline("submit report", datetime(2026, 12, 5, 17, 0, tzinfo=UTC)),
            DeadlineTask,
        ),
        (
            CommandEvent(
                "team meeting",
                datetime(2026, 12, 8, 9, 0, tzinfo=UTC),
                datetime(2026, 12, 8, 10, 0, tzinfo=UTC),
            ),
            EventTask,
        ),
        (CommandRecurring("water plants", "Wednesday at 21:00"), RecurringTask),
    ],
)
def test_scheduled_commands_execute_before_interface_formatting(
    command: CommandDeadline | CommandEvent | CommandRecurring,
    expected_type: type[DeadlineTask | EventTask | RecurringTask],
) -> None:
    """Scheduled creation returns one persisted task for both formatters."""
    tasks = Tasks()

    result = command.execute_command(tasks)

    assert isinstance(result, expected_type)
    assert result is next(iter(tasks))
    assert len(Tasks()) == 1
    assert command.format_for_cli(result) == f"Added:\n{result}"
    assert command.format_for_agent(result) == f"Added:\n{result}"


def test_tasks_resolve_stable_ids_to_cli_positions() -> None:
    """Stable task IDs resolve to their tasks and one-based CLI positions."""
    tasks = Tasks()
    first = TodoTask("first")
    second = TodoTask("second")
    tasks.append(first)
    tasks.append(second)

    assert tasks.get_by_id(second.task_id) is second
    assert tasks.position_for_id(second.task_id) == 2
    assert tasks.get_by_id(99) is None
    assert tasks.position_for_id(99) is None


def test_note_command_executes_before_interface_formatting() -> None:
    """Note replacement returns one persisted task for both formatters."""
    tasks = Tasks()
    task = TodoTask("submit report", note="old note")
    tasks.append(task)
    command = CommandNote(1, "new note")

    result = command.execute_command(tasks)

    assert result is task
    assert task.note == "new note"
    assert next(iter(Tasks())).note == "new note"
    expected = "Noted:\n[T][ ]submit report\nNote: new note"
    assert command.format_for_cli(result) == expected
    assert command.format_for_agent(result) == expected


@pytest.mark.parametrize(
    ("command", "initially_done", "expected_done", "cli_prefix", "agent_prefix"),
    [
        (CommandMark(1), False, True, "Done:", "Completed:"),
        (CommandUnmark(1), True, False, "Not done:", "Reopened:"),
    ],
)
def test_completion_commands_execute_before_interface_formatting(
    command: CommandMark | CommandUnmark,
    initially_done: bool,
    expected_done: bool,
    cli_prefix: str,
    agent_prefix: str,
) -> None:
    """Marking returns one persisted task for CLI and agent formatting."""
    tasks = Tasks()
    task = TodoTask("submit report", done=initially_done)
    tasks.append(task)

    result = command.execute_command(tasks)

    assert result is task
    assert task.done is expected_done
    assert next(iter(Tasks())).done is expected_done
    assert command.format_for_cli(result) == f"{cli_prefix}\n{task}"
    assert command.format_for_agent(result) == f"{agent_prefix}\n{task}"


def test_delete_command_executes_before_interface_formatting() -> None:
    """Deletion returns its task and remaining count for both formatters."""
    tasks = Tasks()
    deleted = TodoTask("remove me")
    remaining = TodoTask("keep me")
    tasks.append(deleted)
    tasks.append(remaining)
    command = CommandDelete(1)

    result = command.execute_command(tasks)

    assert not isinstance(result, str)
    assert result.task is deleted
    assert result.remaining_count == 1
    assert next(iter(Tasks())).description == "keep me"
    assert command.format_for_cli(result) == (
        "Deleted:\n[T][ ]remove me\n1 tasks left."
    )
    assert command.format_for_agent(result) == "Deleted:\n[T][ ]remove me"


def test_todo_date_is_parsed_and_persisted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A todo date survives a later CLI session and remains displayed."""
    created = run_session(
        monkeypatch,
        capsys,
        "todo submit report /on 2026-10-10",
        "bye",
    )

    assert created == "Added:\n[T][ ]submit report (on: Oct 10 2026)\n"

    loaded = run_session(monkeypatch, capsys, "list", "bye")

    assert loaded == (
        "1. [T][ ]submit report (on: Oct 10 2026)\nThat's 1 on your plate.\n"
    )


def test_deadline_due_alias_is_accepted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The CLI accepts the supported /due alias for a deadline."""
    output = run_session(
        monkeypatch,
        capsys,
        "deadline biology assignment /due 2026-01-25",
        "bye",
    )

    assert output == "Added:\n[D][ ]biology assignment (by: Jan 25 2026)\n"


def test_marking_unmarking_noting_and_deleting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify marking, unmarking, noting, and deleting."""
    updated_list = (
        "1. [T][ ]read paper\n"
        "2. [D][ ]renew licence (by: Mar 01 2026)\n"
        "Note: attach receipts\n"
        "3. [D][X]submit Paper (by: Mar 01 2026, 6pm)\n"
        "That's 2 on your plate.\n"
    )
    # setup tasks
    run_session(
        monkeypatch,
        capsys,
        "todo read paper",
        "deadline renew licence /by 2026-03-01",
        "deadline submit Paper /by 2026-03-01 1800",
        "bye",
    )

    steps = [
        # marking
        ("mark 1", "Done:\n[T][X]read paper\n"),
        # unmarking
        ("unmark 1", "Not done:\n[T][ ]read paper\n"),
        # marking
        ("mark 3", "Done:\n[D][X]submit Paper (by: Mar 01 2026, 6pm)\n"),
        # noting
        (
            "note 2 attach receipts",
            "Noted:\n[D][ ]renew licence (by: Mar 01 2026)\nNote: attach receipts\n",
        ),
        # completion and note changes
        ("list", updated_list),
        # deleting
        ("delete 1", "Deleted:\n[T][ ]read paper\n2 tasks left.\n"),
        # deletion and renumbering
        (
            "list",
            (
                "1. [D][ ]renew licence (by: Mar 01 2026)\n"
                "Note: attach receipts\n"
                "2. [D][X]submit Paper (by: Mar 01 2026, 6pm)\n"
                "That's 1 on your plate.\n"
            ),
        ),
    ]

    assert_session(monkeypatch, capsys, steps)


def test_due_queries_by_date_and_time(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify due queries can filter deadlines by date and optional time."""
    run_session(
        monkeypatch,
        capsys,
        "deadline renew licence /by 2026-03-01",
        "deadline submit Paper /by 2026-03-01 1800",
        "bye",
    )

    steps = [
        (
            "due 2026-03-01",
            (
                "1. [D][ ]renew licence (by: Mar 01 2026)\n"
                "2. [D][ ]submit Paper (by: Mar 01 2026, 6pm)\n"
            ),
        ),
        (
            "due 2026-03-01 1800",
            "1. [D][ ]submit Paper (by: Mar 01 2026, 6pm)\n",
        ),
        (
            "due 2026-03-01 1900",
            "No deadlines due on 2026-03-01 1900.\n",
        ),
    ]

    assert_session(monkeypatch, capsys, steps)


def test_filter_by_task_type(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify filtering by task type and handling valid empty filters."""
    run_session(
        monkeypatch,
        capsys,
        "todo buy groceries",
        "deadline submit report /by 2026-10-10",
        "event team meeting /from 2026-10-12 0900 /to 2026-10-12 1000",
        "bye",
    )

    steps = [
        ("filter todo", "1. [T][ ]buy groceries\n"),
        ("filter deadline", "1. [D][ ]submit report (by: Oct 10 2026)\n"),
        (
            "filter event",
            "1. [E][ ]team meeting (from: 2026-10-12 09:00 to: 2026-10-12 10:00)\n",
        ),
        ("filter recurring", 'No tasks found of type "recurring".\n'),
        (
            "list",
            (
                "1. [T][ ]buy groceries\n"
                "2. [D][ ]submit report (by: Oct 10 2026)\n"
                "3. [E][ ]team meeting (from: 2026-10-12 09:00 to: 2026-10-12 10:00)\n"
                "That's 3 on your plate.\n"
            ),
        ),
    ]

    assert_session(monkeypatch, capsys, steps)


def test_invalid_inputs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify missing, malformed, and out-of-range input.

    Includes invalid dates and out-of-range times.
    """
    unknown_command = (
        "Never heard of it. Try: todo, deadline, event, recurring, "
        "list, due, find, filter, mark, unmark, note, delete, bye.\n"
    )
    invalid_deadline = (
        "Invalid deadline. Use a valid date as YYYY-MM-DD, "
        "optionally followed by a time as HHMM (0000–2359).\n"
    )
    steps = [
        # missing input
        ("todo", "Use: todo <description>\n"),
        # missing input
        (
            "deadline submit report",
            "Use: deadline <description> /by YYYY-MM-DD [HHMM]\n",
        ),
        # missing input
        (
            "event meeting /from monday",
            "Use: event <description> /from YYYY-MM-DD HHMM /to YYYY-MM-DD HHMM\n",
        ),
        (
            "event meeting /from 2026-02-30 0900 /to 2026-03-01 1000",
            "Invalid event date or time. Use YYYY-MM-DD HHMM.\n",
        ),
        # missing input
        ("recurring water plants", "Use: recurring <description> /every <rule>\n"),
        # missing input
        ("note 1", "Use: note <number> <note>\n"),
        # missing input
        ("due", "Use: due YYYY-MM-DD [HHMM]\n"),
        # missing input
        ("find", "Use: find <text>\n"),
        # missing input
        ("find   ", "Use: find <text>\n"),
        # missing input
        ("filter", "Use: filter <type>\n"),
        # malformed input
        ("list extra", unknown_command),
        # malformed input
        ("bye extra", unknown_command),
        # malformed input
        ("mark abc", "Use: mark <number>\n"),
        # malformed input
        ("unmark abc", "Use: unmark <number>\n"),
        # malformed input
        ("delete abc", "Use: delete <number>\n"),
        # malformed input
        ("due 2026-3-01", "Use: due YYYY-MM-DD [HHMM]\n"),
        # invalid task type
        ("filter chores", "Use: filter <type>\n"),
        # invalid dates
        ("deadline submit report /by 2026-02-30", invalid_deadline),
        # invalid dates
        (
            "due 2026-02-30",
            (
                "Invalid date or time. Use a valid date as YYYY-MM-DD, "
                "optionally followed by a time as HHMM (0000–2359).\n"
            ),
        ),
        # out-of-range times
        (
            "due 2026-03-01 2400",
            (
                "Invalid date or time. Use a valid date as YYYY-MM-DD, "
                "optionally followed by a time as HHMM (0000–2359).\n"
            ),
        ),
        # out-of-range times
        ("deadline submit report /by 2026-03-01 2400", invalid_deadline),
        # unchanged after invalid input
        ("list", "That's 0 on your plate.\n"),
    ]
    # setup saved file
    run_session(monkeypatch, capsys, "bye")
    path = Path("data/tasks.json")
    original = path.read_text(encoding="utf-8")
    assert_session(monkeypatch, capsys, steps)
    assert path.read_text(encoding="utf-8") == original


def test_saving_and_loading(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify saving and loading, including a missing data folder."""
    # missing data folder
    run_session(monkeypatch, capsys, "bye")
    path = Path("data/tasks.json")
    assert json.loads(path.read_text(encoding="utf-8")) == []

    # saving tasks and changes
    run_session(
        monkeypatch,
        capsys,
        "todo read book",
        "deadline submit report /by 2026-03-02",
        "deadline send slides /by 2026-03-01 2100",
        "event meeting /from 2026-03-01 0900 /to 2026-03-01 1000",
        "recurring water plants /every sunday",
        "todo remove this",
        "mark 1",
        "unmark 1",
        "mark 3",
        "note 2 attach receipts",
        "delete 6",
        "bye",
    )
    saved = path.read_text(encoding="utf-8")

    steps = [
        # loading saved tasks
        (
            "list",
            (
                "1. [T][ ]read book\n"
                "2. [D][ ]submit report (by: Mar 02 2026)\n"
                "Note: attach receipts\n"
                "3. [D][X]send slides (by: Mar 01 2026, 9pm)\n"
                "4. [E][ ]meeting (from: 2026-03-01 09:00 to: 2026-03-01 10:00)\n"
                "5. [R][ ]water plants (every: sunday)\n"
                "That's 4 on your plate.\n"
            ),
        ),
        # `due` after loading
        ("due 2026-03-01", "1. [D][X]send slides (by: Mar 01 2026, 9pm)\n"),
        # `find` after loading
        ("find slides", "1. [D][X]send slides (by: Mar 01 2026, 9pm)\n"),
    ]
    # loading
    assert_session(monkeypatch, capsys, steps)
    assert path.read_text(encoding="utf-8") == saved


def test_deadline_parsing_and_due(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify deadline parsing and `due`."""
    updated_list = (
        "1. [T][ ]read paper\n"
        "2. [D][ ]renew licence (by: Mar 01 2026)\n"
        "Note: attach receipts\n"
        "3. [D][X]submit Paper (by: Mar 01 2026, 6pm)\n"
        "That's 2 on your plate.\n"
    )
    # setup tasks
    run_session(
        monkeypatch,
        capsys,
        "todo read paper",
        "deadline renew licence /by 2026-03-01",
        "deadline submit Paper /by 2026-03-01 1800",
        "mark 3",
        "note 2 attach receipts",
        "bye",
    )

    steps = [
        # `due` matches
        (
            "due 2026-03-01",
            (
                "1. [D][ ]renew licence (by: Mar 01 2026)\n"
                "Note: attach receipts\n"
                "2. [D][X]submit Paper (by: Mar 01 2026, 6pm)\n"
            ),
        ),
        # `due` without matches
        ("due 2026-03-02", "No deadlines due on 2026-03-02.\n"),
        # unchanged after `due`
        ("list", updated_list),
    ]

    assert_session(monkeypatch, capsys, steps)


def test_find(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify case-insensitive partial matching with `find`."""
    matches = "1. [T][ ]read paper\n2. [D][X]submit Paper (by: Mar 01 2026, 6pm)\n"
    updated_list = (
        "1. [T][ ]read paper\n"
        "2. [D][ ]renew licence (by: Mar 01 2026)\n"
        "Note: attach receipts\n"
        "3. [D][X]submit Paper (by: Mar 01 2026, 6pm)\n"
        "That's 2 on your plate.\n"
    )
    # setup tasks
    run_session(
        monkeypatch,
        capsys,
        "todo read paper",
        "deadline renew licence /by 2026-03-01",
        "deadline submit Paper /by 2026-03-01 1800",
        "mark 3",
        "note 2 attach receipts",
        "bye",
    )

    steps = [
        # case-insensitive partial matching with `find`
        ("find PAP", matches),
        # case-insensitive partial matching with `find`
        ("find APE", matches),
        # `find` excludes notes
        ("find receipts", 'No tasks found matching "receipts".\n'),
        # unchanged after `find`
        ("list", updated_list),
    ]

    assert_session(monkeypatch, capsys, steps)
