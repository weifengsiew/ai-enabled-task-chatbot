"""Define commands that modify existing tasks."""

from __future__ import annotations

import re

from .parser import _parse_number_command
from .read_task_commands import (
    Command,
    CommandResult,
    DeletedTaskResult,
    _format_missing_task_message,
    _get_task_by_number,
)
from .task import Task
from .tasks import Tasks


class CommandMark(Command):
    """Mark a task as done."""

    def __init__(self, task_number: int) -> None:
        self.command_keyword = "mark"
        self.command_usage = "mark <number>"
        self.command_pattern = re.compile(r"^mark\s+(.+)$")
        self.unmatched_command_pattern_message = f"Use: {self.command_usage}"
        self.success_message_prefix = "Done:"
        self.task_number = task_number

    @classmethod
    def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
        """Return whether user response matches command keyword."""

        command = cls(0)
        matched_keyword = (
            command.command_keyword == user_response
            or user_response.startswith(f"{command.command_keyword} ")
        )
        return matched_keyword

    @classmethod
    def parse_user_response_with_command_pattern(
        cls, user_response: str
    ) -> CommandMark | str | None:
        """Return command if user response matches command pattern, else None."""
        return _parse_number_command(cls(0), user_response)

    def execute_command(self, tasks: Tasks) -> Task | str:
        """Mark and return one task without interface-specific formatting."""

        task = _get_task_by_number(tasks, self.task_number)
        if task is None:
            return _format_missing_task_message(tasks, self.task_number)

        task.done = True
        tasks.save()
        return task

    def format_for_cli(self, result: CommandResult) -> str:
        """Format a completed task for the command-line interface."""
        if isinstance(result, str):
            return result
        if not isinstance(result, Task):
            raise TypeError("Expected a completed task result.")
        return f"{self.success_message_prefix}\n{result}"

    def format_for_agent(self, result: CommandResult) -> str:
        """Format a completed task for the task assistant."""
        if isinstance(result, str):
            return result
        if not isinstance(result, Task):
            raise TypeError("Expected a completed task result.")
        return f"Completed:\n{result}"

    @classmethod
    def run_as_tool(cls, username: str, task_id: int) -> str:
        """Run task completion as an authenticated agent tool."""
        tasks = Tasks(username)
        position = tasks.position_for_id(task_id)
        if position is None:
            return f"ERROR: no task with id {task_id} belongs to this user."
        command = cls(position)
        result = command.execute_command(tasks)
        return command.format_for_agent(result)


class CommandUnmark(Command):
    """Mark a task as incomplete."""

    def __init__(self, task_number: int) -> None:
        self.command_keyword = "unmark"
        self.command_usage = "unmark <number>"
        self.command_pattern = re.compile(r"^unmark\s+(.+)$")
        self.unmatched_command_pattern_message = f"Use: {self.command_usage}"
        self.success_message_prefix = "Not done:"
        self.task_number = task_number

    @classmethod
    def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
        """Return whether user response matches command keyword."""

        command = cls(0)
        matched_keyword = (
            command.command_keyword == user_response
            or user_response.startswith(f"{command.command_keyword} ")
        )
        return matched_keyword

    @classmethod
    def parse_user_response_with_command_pattern(
        cls, user_response: str
    ) -> CommandUnmark | str | None:
        """Return command if user response matches command pattern, else None."""
        return _parse_number_command(cls(0), user_response)

    def execute_command(self, tasks: Tasks) -> Task | str:
        """Unmark and return one task without interface-specific formatting."""

        task = _get_task_by_number(tasks, self.task_number)
        if task is None:
            return _format_missing_task_message(tasks, self.task_number)

        task.done = False
        tasks.save()
        return task

    def format_for_cli(self, result: CommandResult) -> str:
        """Format an incomplete task for the command-line interface."""
        if isinstance(result, str):
            return result
        if not isinstance(result, Task):
            raise TypeError("Expected an incomplete task result.")
        return f"{self.success_message_prefix}\n{result}"

    def format_for_agent(self, result: CommandResult) -> str:
        """Format a reopened task for the task assistant."""
        if isinstance(result, str):
            return result
        if not isinstance(result, Task):
            raise TypeError("Expected an incomplete task result.")
        return f"Reopened:\n{result}"

    @classmethod
    def run_as_tool(cls, username: str, task_id: int) -> str:
        """Run task reopening as an authenticated agent tool."""
        tasks = Tasks(username)
        position = tasks.position_for_id(task_id)
        if position is None:
            return f"ERROR: no task with id {task_id} belongs to this user."
        command = cls(position)
        result = command.execute_command(tasks)
        return command.format_for_agent(result)


class CommandNote(Command):
    """Replace a task's note."""

    def __init__(self, task_number: int, note: str) -> None:
        self.command_keyword = "note"
        self.command_usage = "note <number> <note>"
        self.command_pattern = re.compile(r"^note\s+(\d+)\s+(.+)$")
        self.unmatched_command_pattern_message = f"Use: {self.command_usage}"
        self.success_message_prefix = "Noted:"
        self.task_number = task_number
        self.note = note

    @classmethod
    def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
        """Return whether user response matches command keyword."""

        command = cls(0, "")
        matched_keyword = (
            command.command_keyword == user_response
            or user_response.startswith(f"{command.command_keyword} ")
        )
        return matched_keyword

    @classmethod
    def parse_user_response_with_command_pattern(
        cls, user_response: str
    ) -> CommandNote | str | None:
        """Return command if user response matches command pattern, else None."""
        matched_keyword = cls.match_user_response_with_command_keyword(user_response)
        if not matched_keyword:
            return None

        command = cls(0, "")
        matched_command_pattern = command.command_pattern.fullmatch(user_response)
        if matched_command_pattern is None:
            return command.unmatched_command_pattern_message

        parsed_command = cls(
            int(matched_command_pattern.group(1)), matched_command_pattern.group(2)
        )
        return parsed_command

    def execute_command(self, tasks: Tasks) -> Task | str:
        """Replace and return a task note without interface formatting."""

        task = _get_task_by_number(tasks, self.task_number)
        if task is None:
            return _format_missing_task_message(tasks, self.task_number)

        task.note = self.note
        tasks.save()
        return task

    def format_for_cli(self, result: CommandResult) -> str:
        """Format a note replacement for the command-line interface."""
        if isinstance(result, str):
            return result
        if not isinstance(result, Task):
            raise TypeError("Expected an updated task result.")
        return f"{self.success_message_prefix}\n{result}"

    def format_for_agent(self, result: CommandResult) -> str:
        """Format a note replacement for the task assistant."""
        return self.format_for_cli(result)

    @classmethod
    def run_as_tool(cls, username: str, task_id: int, note: str) -> str:
        """Run note replacement as an authenticated agent tool."""
        tasks = Tasks(username)
        position = tasks.position_for_id(task_id)
        if position is None:
            return f"ERROR: no task with id {task_id} belongs to this user."
        command = cls(position, note.strip())
        result = command.execute_command(tasks)
        return command.format_for_agent(result)


class CommandDelete(Command):
    """Delete a task."""

    def __init__(self, task_number: int) -> None:
        self.command_keyword = "delete"
        self.command_usage = "delete <number>"
        self.command_pattern = re.compile(r"^delete\s+(.+)$")
        self.unmatched_command_pattern_message = f"Use: {self.command_usage}"
        self.success_message_prefix = "Deleted:"
        self.task_number = task_number

    @classmethod
    def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
        """Return whether user response matches command keyword."""

        command = cls(0)
        matched_keyword = (
            command.command_keyword == user_response
            or user_response.startswith(f"{command.command_keyword} ")
        )
        return matched_keyword

    @classmethod
    def parse_user_response_with_command_pattern(
        cls, user_response: str
    ) -> CommandDelete | str | None:
        """Return command if user response matches command pattern, else None."""
        return _parse_number_command(cls(0), user_response)

    def execute_command(self, tasks: Tasks) -> DeletedTaskResult | str:
        """Delete a task and return its structured result."""
        task = _get_task_by_number(tasks, self.task_number)
        if task is None:
            return _format_missing_task_message(tasks, self.task_number)

        deleted_task = tasks.pop(self.task_number - 1)
        tasks.save()
        return DeletedTaskResult(deleted_task, len(tasks))

    def format_for_cli(self, result: CommandResult) -> str:
        """Format a deletion for the command-line interface."""
        if isinstance(result, str):
            return result
        if not isinstance(result, DeletedTaskResult):
            raise TypeError("Expected a deleted-task result.")
        return (
            f"{self.success_message_prefix}\n{result.task}\n"
            f"{result.remaining_count} tasks left."
        )

    def format_for_agent(self, result: CommandResult) -> str:
        """Format a deletion for the task assistant."""
        if isinstance(result, str):
            return result
        if not isinstance(result, DeletedTaskResult):
            raise TypeError("Expected a deleted-task result.")
        return f"{self.success_message_prefix}\n{result.task}"

    @classmethod
    def run_as_tool(cls, username: str, task_id: int) -> str:
        """Run deletion as an authenticated agent tool."""
        tasks = Tasks(username)
        position = tasks.position_for_id(task_id)
        if position is None:
            return f"ERROR: no task with id {task_id} belongs to this user."
        command = cls(position)
        result = command.execute_command(tasks)
        return command.format_for_agent(result)
