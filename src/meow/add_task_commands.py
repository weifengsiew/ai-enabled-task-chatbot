"""Define commands that create tasks."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time

from .parser import _parse_datetime_parts
from .read_task_commands import Command, CommandResult
from .task import DeadlineTask, EventTask, RecurringTask, TodoTask
from .tasks import Tasks


class CommandToDo(Command):
    """Add a todo task with an optional date."""

    def __init__(self, task_description: str, due_date: date | None = None) -> None:
        self.command_keyword = "todo"
        self.command_usage = "todo <description> [/on YYYY-MM-DD]"
        self.command_pattern = re.compile(r"^todo\s+(.+?)(?:\s+/on\s+(.+))?$")
        self.unmatched_command_pattern_message = "Use: todo <description>"
        self.invalid_date_message = "Invalid todo date. Use YYYY-MM-DD."
        self.success_message_prefix = "Added:"
        self.minimum_description_length = 1
        self.maximum_description_length = 500
        self.task_description = task_description
        self.due_date = due_date

    @classmethod
    def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
        """Return whether user response matches command keyword."""

        command = cls("")
        matched_keyword = (
            command.command_keyword == user_response
            or user_response.startswith(f"{command.command_keyword} ")
        )
        return matched_keyword

    @classmethod
    def parse_user_response_with_command_pattern(
        cls, user_response: str
    ) -> Command | str | None:
        """Return command if user response matches command pattern, else None."""

        matched_keyword = cls.match_user_response_with_command_keyword(user_response)
        if not matched_keyword:
            return None

        command = cls("")
        matched_command_pattern = command.command_pattern.fullmatch(user_response)
        if matched_command_pattern is None:
            return command.unmatched_command_pattern_message

        date_text = matched_command_pattern.group(2)
        due_date = None
        if date_text is not None:
            parsed = _parse_datetime_parts(date_text)
            if parsed is None or parsed[1] is not None:
                return command.invalid_date_message
            due_date = parsed[0]
        parsed_command = cls(matched_command_pattern.group(1), due_date)
        return parsed_command

    def execute_command(self, tasks: Tasks) -> TodoTask:
        """Create and return one todo without interface-specific formatting."""
        task = TodoTask(self.task_description, self.due_date)
        tasks.append(task)
        tasks.save()
        return task

    def format_for_cli(self, result: CommandResult) -> str:
        """Format a created todo for the command-line interface."""
        if not isinstance(result, TodoTask):
            raise TypeError("Expected a created todo result.")
        return f"{self.success_message_prefix}\n{result}"

    def format_for_agent(self, result: CommandResult) -> str:
        """Format a created todo for the task assistant."""
        return self.format_for_cli(result)

    @classmethod
    def run_as_tool(
        cls,
        username: str,
        description: str,
        due_date: str | None = None,
    ) -> str:
        """Run todo creation as an authenticated agent tool."""
        parsed_date = date.fromisoformat(due_date) if due_date is not None else None
        command = cls(description.strip(), parsed_date)
        result = command.execute_command(Tasks(username))
        return command.format_for_agent(result)


class CommandDeadline(Command):
    """Add a deadline task."""

    def __init__(self, task_description: str, due_datetime: datetime) -> None:
        self.command_keyword = "deadline"
        self.command_usage = "deadline <description> /by YYYY-MM-DD [HHMM]"
        self.command_pattern = re.compile(r"^deadline\s+(.+?)\s+/(?:by|due)\s+(.+)$")
        self.unmatched_command_pattern_message = f"Use: {self.command_usage}"
        self.invalid_datetime_message = (
            "Invalid deadline. Use a valid date as YYYY-MM-DD, "
            "optionally followed by a time as HHMM (0000–2359)."
        )
        self.success_message_prefix = "Added:"
        self.task_description = task_description
        self.due_datetime = due_datetime

    @classmethod
    def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
        """Return whether user response matches command keyword."""

        minimum_datetime = datetime.min.replace(tzinfo=UTC)
        command = cls("", minimum_datetime)
        matched_keyword = (
            command.command_keyword == user_response
            or user_response.startswith(f"{command.command_keyword} ")
        )
        return matched_keyword

    @classmethod
    def parse_user_response_with_command_pattern(
        cls, user_response: str
    ) -> CommandDeadline | str | None:
        """Return command if user response matches command pattern, else None."""

        matched_keyword = cls.match_user_response_with_command_keyword(user_response)
        if not matched_keyword:
            return None

        minimum_datetime = datetime.min.replace(tzinfo=UTC)
        command = cls("", minimum_datetime)
        matched_command_pattern = command.command_pattern.fullmatch(user_response)
        if matched_command_pattern is None:
            return command.unmatched_command_pattern_message

        parsed = _parse_datetime_parts(matched_command_pattern.group(2))
        if parsed is None:
            return command.invalid_datetime_message

        due_date, due_time = parsed
        due_datetime = datetime.combine(due_date, due_time or time.min, tzinfo=UTC)
        parsed_command = cls(matched_command_pattern.group(1), due_datetime)
        return parsed_command

    def execute_command(self, tasks: Tasks) -> DeadlineTask:
        """Create and return one deadline without interface formatting."""
        task = DeadlineTask(self.task_description, self.due_datetime)
        tasks.append(task)
        tasks.save()
        return task

    def format_for_cli(self, result: CommandResult) -> str:
        """Format a created deadline for the command-line interface."""
        if not isinstance(result, DeadlineTask):
            raise TypeError("Expected a created deadline result.")
        return f"{self.success_message_prefix}\n{result}"

    def format_for_agent(self, result: CommandResult) -> str:
        """Format a created deadline for the task assistant."""
        return self.format_for_cli(result)

    @classmethod
    def run_as_tool(
        cls,
        username: str,
        description: str,
        due_date: str,
        due_time: str | None = None,
    ) -> str:
        """Run deadline creation as an authenticated agent tool."""
        parsed_date = date.fromisoformat(due_date)
        parsed_time = time.fromisoformat(due_time) if due_time is not None else time.min
        command = cls(
            description.strip(),
            datetime.combine(parsed_date, parsed_time, tzinfo=UTC),
        )
        result = command.execute_command(Tasks(username))
        return command.format_for_agent(result)


class CommandEvent(Command):
    """Add an event task."""

    def __init__(
        self, task_description: str, start_datetime: datetime, end_datetime: datetime
    ) -> None:
        self.command_keyword = "event"
        self.command_usage = (
            "event <description> /from YYYY-MM-DD HHMM /to YYYY-MM-DD HHMM"
        )
        self.command_pattern = re.compile(
            r"^event\s+(.+?)\s+/from\s+(.+?)\s+/to\s+(.+)$"
        )
        self.unmatched_command_pattern_message = f"Use: {self.command_usage}"
        self.invalid_datetime_message = (
            "Invalid event date or time. Use YYYY-MM-DD HHMM."
        )
        self.success_message_prefix = "Added:"
        self.task_description = task_description
        self.start_datetime = start_datetime
        self.end_datetime = end_datetime

    @classmethod
    def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
        """Return whether user response matches command keyword."""

        minimum_datetime = datetime.min.replace(tzinfo=UTC)
        command = cls("", minimum_datetime, minimum_datetime)
        matched_keyword = (
            command.command_keyword == user_response
            or user_response.startswith(f"{command.command_keyword} ")
        )
        return matched_keyword

    @classmethod
    def parse_user_response_with_command_pattern(
        cls, user_response: str
    ) -> CommandEvent | str | None:
        """Return command if user response matches command pattern, else None."""

        matched_keyword = cls.match_user_response_with_command_keyword(user_response)
        if not matched_keyword:
            return None

        minimum_datetime = datetime.min.replace(tzinfo=UTC)
        command = cls("", minimum_datetime, minimum_datetime)
        matched_command_pattern = command.command_pattern.fullmatch(user_response)
        if matched_command_pattern is None:
            return command.unmatched_command_pattern_message
        start_parts = _parse_datetime_parts(matched_command_pattern.group(2))
        end_parts = _parse_datetime_parts(matched_command_pattern.group(3))
        if start_parts is None or end_parts is None:
            return command.invalid_datetime_message
        start_date, start_time = start_parts
        end_date, end_time = end_parts
        start_datetime = datetime.combine(
            start_date, start_time or time.min, tzinfo=UTC
        )
        end_datetime = datetime.combine(end_date, end_time or time.min, tzinfo=UTC)
        parsed_command = cls(
            matched_command_pattern.group(1),
            start_datetime,
            end_datetime,
        )
        return parsed_command

    def execute_command(self, tasks: Tasks) -> EventTask:
        """Create and return one event without interface-specific formatting."""
        task = EventTask(self.task_description, self.start_datetime, self.end_datetime)
        tasks.append(task)
        tasks.save()
        return task

    def format_for_cli(self, result: CommandResult) -> str:
        """Format a created event for the command-line interface."""
        if not isinstance(result, EventTask):
            raise TypeError("Expected a created event result.")
        return f"{self.success_message_prefix}\n{result}"

    def format_for_agent(self, result: CommandResult) -> str:
        """Format a created event for the task assistant."""
        return self.format_for_cli(result)

    @classmethod
    def run_as_tool(
        cls,
        username: str,
        description: str,
        start_at: str,
        end_at: str,
    ) -> str:
        """Run event creation as an authenticated agent tool."""
        command = cls(
            description.strip(),
            datetime.fromisoformat(start_at).replace(tzinfo=UTC),
            datetime.fromisoformat(end_at).replace(tzinfo=UTC),
        )
        result = command.execute_command(Tasks(username))
        return command.format_for_agent(result)


class CommandRecurring(Command):
    """Add a recurring task."""

    def __init__(self, task_description: str, recurrence_rule: str) -> None:
        self.command_keyword = "recurring"
        self.command_usage = "recurring <description> /every <rule>"
        self.command_pattern = re.compile(r"^recurring\s+(.+?)\s+/every\s+(.+)$")
        self.unmatched_command_pattern_message = f"Use: {self.command_usage}"
        self.success_message_prefix = "Added:"
        self.task_description = task_description
        self.recurrence_rule = recurrence_rule

    @classmethod
    def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
        """Return whether user response matches command keyword."""

        command = cls("", "")
        matched_keyword = (
            command.command_keyword == user_response
            or user_response.startswith(f"{command.command_keyword} ")
        )
        return matched_keyword

    @classmethod
    def parse_user_response_with_command_pattern(
        cls, user_response: str
    ) -> CommandRecurring | str | None:
        """Return command if user response matches command pattern, else None."""

        matched_keyword = cls.match_user_response_with_command_keyword(user_response)
        if not matched_keyword:
            return None

        command = cls("", "")
        matched_command_pattern = command.command_pattern.fullmatch(user_response)
        if matched_command_pattern is None:
            return command.unmatched_command_pattern_message

        parsed_command = cls(
            matched_command_pattern.group(1),
            matched_command_pattern.group(2),
        )
        return parsed_command

    def execute_command(self, tasks: Tasks) -> RecurringTask:
        """Create and return one recurring task without interface formatting."""
        task = RecurringTask(self.task_description, self.recurrence_rule)
        tasks.append(task)
        tasks.save()
        return task

    def format_for_cli(self, result: CommandResult) -> str:
        """Format a created recurring task for the command-line interface."""
        if not isinstance(result, RecurringTask):
            raise TypeError("Expected a created recurring-task result.")
        return f"{self.success_message_prefix}\n{result}"

    def format_for_agent(self, result: CommandResult) -> str:
        """Format a created recurring task for the task assistant."""
        return self.format_for_cli(result)

    @classmethod
    def run_as_tool(
        cls,
        username: str,
        description: str,
        weekday: str,
        time: str | None = None,
    ) -> str:
        """Run recurring-task creation as an authenticated agent tool."""
        recurrence_rule = f"{weekday} at {time}" if time is not None else weekday
        command = cls(description.strip(), recurrence_rule)
        result = command.execute_command(Tasks(username))
        return command.format_for_agent(result)
