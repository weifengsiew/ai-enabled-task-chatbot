"""Provide optional AI assistance for Meow's task workspace."""

import json
import logging
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, cast

from openai import OpenAI, OpenAIError

from meow.configuration import LLM_HISTORY_MESSAGE_LIMIT, PROMPT_FILES
from meow.configuration import (
    LLM_TOOL_ROUND_LIMIT as CONFIGURED_LLM_TOOL_ROUND_LIMIT,
)
from meow.task import Task, TodoTask
from meow.tasks import Tasks

LLM_BASE_URL_VARIABLE = "MEOW_LLM_BASE_URL"
LLM_API_KEY_VARIABLE = "MEOW_LLM_API_KEY"
LLM_MODEL_VARIABLE = "MEOW_LLM_MODEL"
LLM_REASONING_EFFORT_VARIABLE = "MEOW_LLM_REASONING_EFFORT"
LLM_TOOL_ROUND_LIMIT = CONFIGURED_LLM_TOOL_ROUND_LIMIT
MAX_TOOL_RESULT_CHARACTERS = 4000
LOGGER = logging.getLogger(__name__)
TASK_ASSISTANT_PROMPT = "\n\n".join(
    path.read_text(encoding="utf-8").strip() for path in PROMPT_FILES
)


@dataclass(frozen=True)
class Tool:
    """Describe one task tool and its server-side execution policy."""

    name: str
    description: str
    parameters: dict[str, Any]
    function: Callable[..., str]
    permission: Literal["read", "write"]

    def schema(self) -> dict[str, Any]:
        """Return the function schema sent to the language model."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass
class PendingAction:
    """Hold one validated write call until the user approves or declines it."""

    username: str
    tool_name: str
    arguments: str
    tool_call_id: str
    messages: list[dict[str, Any]]
    next_tool_round: int
    confirmation: str
    handled: bool = False


def _format_tasks(tasks: Sequence[Task]) -> str:
    """Return task records with their stable identifiers."""
    if not tasks:
        return "The user has no saved tasks."
    return "\n".join(f"#{task.task_id}: {task}" for task in tasks)


def _list_tasks(username: str) -> str:
    """Return all tasks belonging to one authenticated user."""
    return _format_tasks(list(Tasks(username)))


def _find_tasks(username: str, query: str) -> str:
    """Return the user's tasks whose descriptions contain the query."""
    search_text = query.casefold()
    matches = [
        task for task in Tasks(username) if search_text in task.description.casefold()
    ]
    if not matches:
        return f'No tasks found matching "{query}".'
    return _format_tasks(matches)


def _create_todo(username: str, description: str, due_date: str | None = None) -> str:
    """Create one todo for the authenticated user after approval."""
    parsed_date = date.fromisoformat(due_date) if due_date is not None else None
    task = TodoTask(description.strip(), parsed_date)
    tasks = Tasks(username)
    tasks.append(task)
    tasks.save()
    return f"Added:\n{task}"


TOOLS = (
    Tool(
        name="list_tasks",
        description=(
            "List all tasks saved by the authenticated user. Use this when the user "
            "asks what is on their list or needs an overview. Returns task records "
            "labelled with stable task ids. This tool never changes tasks."
        ),
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        function=_list_tasks,
        permission="read",
    ),
    Tool(
        name="find_tasks",
        description=(
            "Find the authenticated user's tasks whose descriptions contain some "
            "text, ignoring letter case. Use this for a search about a topic or task "
            "name; use list_tasks for a complete overview. Returns matching task "
            "records labelled with stable task ids. This tool never changes tasks."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 500,
                    "description": "Text to find in task descriptions.",
                }
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        function=_find_tasks,
        permission="read",
    ),
    Tool(
        name="create_todo",
        description=(
            "Create a todo for the authenticated user. Use only when the user clearly "
            "asks to add or create a todo, never for questions about existing tasks. "
            "This changes saved tasks and always requires the user to approve the exact "
            "description and optional date before it runs."
        ),
        parameters={
            "type": "object",
            "properties": {
                "description": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 500,
                    "pattern": r"^.*\S.*$",
                    "description": "What needs to be done.",
                },
                "due_date": {
                    "type": "string",
                    "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
                    "format": "date",
                    "description": (
                        "Optional todo date as YYYY-MM-DD. Omit when no date was given."
                    ),
                },
            },
            "required": ["description"],
            "additionalProperties": False,
        },
        function=_create_todo,
        permission="write",
    ),
)


def llm_configuration_error() -> str | None:
    """Return a user-facing configuration error, or None when configured."""
    missing = [
        name
        for name in (LLM_BASE_URL_VARIABLE, LLM_API_KEY_VARIABLE, LLM_MODEL_VARIABLE)
        if not os.environ.get(name)
    ]
    if missing:
        return f"Configure these environment variables first: {', '.join(missing)}."
    return None


def _build_messages(
    question: str,
    conversation: Sequence[tuple[str, str]],
) -> list[dict[str, Any]]:
    """Build the role-tagged messages for a task-assistant request."""
    return [
        {"role": "system", "content": TASK_ASSISTANT_PROMPT},
        *(
            {"role": role, "content": content}
            for role, content in conversation[-LLM_HISTORY_MESSAGE_LIMIT:]
        ),
        {"role": "user", "content": question},
    ]


def _validate_arguments(tool: Tool, arguments: dict[str, object]) -> str | None:
    """Return an argument validation error, or None when valid."""
    properties = cast(dict[str, dict[str, object]], tool.parameters["properties"])
    required = cast(list[str], tool.parameters["required"])
    missing = [name for name in required if name not in arguments]
    if missing:
        return f"missing required argument: {missing[0]}"

    unexpected = [name for name in arguments if name not in properties]
    if unexpected:
        return f"unexpected argument: {unexpected[0]}"

    for name, value in arguments.items():
        specification = properties[name]
        if specification.get("type") == "string" and not isinstance(value, str):
            return f"{name} must be a string"
        if isinstance(value, str):
            minimum = specification.get("minLength")
            maximum = specification.get("maxLength")
            if isinstance(minimum, int) and len(value) < minimum:
                return f"{name} is too short"
            if isinstance(maximum, int) and len(value) > maximum:
                return f"{name} is too long"
            pattern = specification.get("pattern")
            if isinstance(pattern, str) and re.fullmatch(pattern, value) is None:
                return f"{name} has an invalid format"
            if specification.get("format") == "date":
                try:
                    date.fromisoformat(value)
                except ValueError:
                    return f"{name} must be a valid date"
    return None


def _parse_tool_call(
    name: str, arguments: str
) -> tuple[Tool | None, dict[str, object] | None, str | None]:
    """Parse and validate a requested tool call without executing it."""
    tools_by_name = {tool.name: tool for tool in TOOLS}
    if name not in tools_by_name:
        return None, None, f"ERROR: there is no tool called {name!r}."
    tool = tools_by_name[name]

    try:
        parsed_arguments = json.loads(arguments or "{}")
    except json.JSONDecodeError as error:
        return None, None, f"ERROR: arguments were not valid JSON ({error.msg})."
    if not isinstance(parsed_arguments, dict):
        return None, None, "ERROR: tool arguments must be a JSON object."
    typed_arguments = cast(dict[str, object], parsed_arguments)

    if validation_error := _validate_arguments(tool, typed_arguments):
        return (
            None,
            None,
            f"ERROR: invalid arguments for {name}: {validation_error}.",
        )
    return tool, typed_arguments, None


def _execute_tool(
    name: str,
    arguments: str,
    username: str,
    *,
    allow_write: bool = False,
) -> str:
    """Safely execute one model-requested tool and return model-readable text."""
    tool, typed_arguments, error = _parse_tool_call(name, arguments)
    if error is not None:
        return error
    if tool is None or typed_arguments is None:
        return "ERROR: the tool call could not be prepared."
    if tool.permission == "write" and not allow_write:
        return "DENIED: this write tool requires explicit user approval."

    # A tool is an execution boundary, so every failure must return to the model.
    try:
        result = tool.function(username, **typed_arguments)
    except Exception as error:  # noqa: BLE001
        result = f"ERROR: {name} failed ({type(error).__name__})."
    if len(result) > MAX_TOOL_RESULT_CHARACTERS:
        omitted = len(result) - MAX_TOOL_RESULT_CHARACTERS
        result = (
            result[:MAX_TOOL_RESULT_CHARACTERS] + f"\n...[cut {omitted} characters]"
        )
    return result


def _confirmation(tool: Tool, arguments: dict[str, object]) -> str:
    """Return the confirmation question for a validated write tool."""
    if tool.name == "create_todo":
        description = cast(str, arguments["description"]).strip()
        due_date = arguments.get("due_date")
        date_text = f" for {due_date}" if due_date is not None else ""
        return f'Create todo "{description}"{date_text}?'
    return f"Allow {tool.name}?"


def _assistant_message(message: Any) -> dict[str, Any]:
    """Convert an SDK assistant message into reusable message data."""
    result: dict[str, Any] = {"role": "assistant", "content": message.content}
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        result["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.function.name,
                    "arguments": call.function.arguments,
                },
            }
            for call in tool_calls
        ]
    return result


def _openai_client() -> OpenAI:
    """Return the configured OpenAI-compatible client."""
    return OpenAI(
        api_key=os.environ[LLM_API_KEY_VARIABLE],
        base_url=os.environ[LLM_BASE_URL_VARIABLE],
    )


def _run_agent(
    client: Any,
    username: str,
    messages: list[dict[str, Any]],
    start_tool_round: int = 0,
) -> str | PendingAction:
    """Run tool-call rounds until the model answers or requests approval."""
    schemas = [tool.schema() for tool in TOOLS]
    for tool_round in range(start_tool_round, LLM_TOOL_ROUND_LIMIT + 1):
        request: dict[str, Any] = {
            "model": os.environ[LLM_MODEL_VARIABLE],
            "messages": cast(Any, messages),
            "tools": cast(Any, schemas),
        }
        if reasoning_effort := os.environ.get(LLM_REASONING_EFFORT_VARIABLE):
            request["reasoning_effort"] = reasoning_effort
        response = client.chat.completions.create(**request)
        choice = response.choices[0]
        message = choice.message
        tool_calls = getattr(message, "tool_calls", None) or []
        if not tool_calls:
            if choice.finish_reason != "stop":
                return (
                    "The task assistant returned an incomplete answer "
                    f"({choice.finish_reason})."
                )
            return message.content or "The task assistant returned an empty answer."

        if tool_round == LLM_TOOL_ROUND_LIMIT:
            return "The task assistant reached its tool-call limit."

        messages.append(_assistant_message(message))
        prepared_calls = [
            _parse_tool_call(call.function.name, call.function.arguments)
            for call in tool_calls
        ]
        has_write = any(
            tool is not None and tool.permission == "write"
            for tool, _arguments, _error in prepared_calls
        )
        if has_write and len(tool_calls) != 1:
            for call in tool_calls:
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": "ERROR: request a write tool by itself.",
                    }
                )
            continue

        for call, prepared in zip(tool_calls, prepared_calls, strict=True):
            tool, arguments, error = prepared
            if (
                tool is not None
                and arguments is not None
                and tool.permission == "write"
            ):
                return PendingAction(
                    username=username,
                    tool_name=tool.name,
                    arguments=call.function.arguments,
                    tool_call_id=call.id,
                    messages=messages.copy(),
                    next_tool_round=tool_round + 1,
                    confirmation=_confirmation(tool, arguments),
                )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": error
                    or _execute_tool(
                        call.function.name,
                        call.function.arguments,
                        username,
                    ),
                }
            )
    return "The task assistant reached its tool-call limit."


def ask_task_assistant(
    username: str,
    question: str,
    conversation: Sequence[tuple[str, str]] = (),
) -> str | PendingAction:
    """Ask the configured agent for assistance with the user's tasks."""
    if configuration_error := llm_configuration_error():
        return configuration_error

    try:
        return _run_agent(
            _openai_client(),
            username,
            _build_messages(question, conversation),
        )
    except (OpenAIError, ValueError, IndexError) as error:
        LOGGER.exception("Task assistant request failed")
        return f"The task assistant request failed ({type(error).__name__})."


def resolve_pending_action(
    username: str, pending: PendingAction, approved: bool
) -> str | PendingAction:
    """Resolve one pending write action and continue the agent conversation."""
    if pending.username != username:
        return "DENIED: this task action belongs to another user."
    if pending.handled:
        return "This task action was already handled."
    pending.handled = True

    if configuration_error := llm_configuration_error():
        return configuration_error

    result = (
        _execute_tool(
            pending.tool_name,
            pending.arguments,
            username,
            allow_write=True,
        )
        if approved
        else "DENIED: the user declined this action. Do not retry it."
    )
    messages = pending.messages.copy()
    messages.append(
        {
            "role": "tool",
            "tool_call_id": pending.tool_call_id,
            "content": result,
        }
    )
    try:
        return _run_agent(
            _openai_client(),
            username,
            messages,
            pending.next_tool_round,
        )
    except (OpenAIError, ValueError, IndexError) as error:
        LOGGER.exception("Task assistant request failed")
        return f"The task assistant request failed ({type(error).__name__})."
