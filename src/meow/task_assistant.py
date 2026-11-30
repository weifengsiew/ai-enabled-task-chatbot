"""Provide optional AI assistance for Meow's task workspace."""

import os
from collections.abc import Sequence
from typing import Any, cast

from openai import OpenAI, OpenAIError

from meow.configuration import LLM_HISTORY_MESSAGE_LIMIT, PROMPT_FILES
from meow.tasks import Tasks

LLM_BASE_URL_VARIABLE = "MEOW_LLM_BASE_URL"
LLM_API_KEY_VARIABLE = "MEOW_LLM_API_KEY"
LLM_MODEL_VARIABLE = "MEOW_LLM_MODEL"
TASK_ASSISTANT_PROMPT = "\n\n".join(
    path.read_text(encoding="utf-8").strip() for path in PROMPT_FILES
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


def _task_context(username: str) -> str:
    """Return the user's tasks as model context."""
    tasks = Tasks(username)
    if not len(tasks):
        return "The user has no saved tasks."
    return "\n".join(f"#{task.task_id}: {task}" for task in tasks)


def _build_messages(
    username: str,
    question: str,
    conversation: Sequence[tuple[str, str]],
) -> list[dict[str, str]]:
    """Build the role-tagged messages for a task-assistant request."""
    return [
        {
            "role": "system",
            "content": TASK_ASSISTANT_PROMPT,
        },
        {
            "role": "user",
            "content": f"<task_context>\n{_task_context(username)}\n</task_context>",
        },
        *(
            {"role": role, "content": content}
            for role, content in conversation[-LLM_HISTORY_MESSAGE_LIMIT:]
        ),
        {"role": "user", "content": question},
    ]


def ask_task_assistant(
    username: str,
    question: str,
    conversation: Sequence[tuple[str, str]] = (),
) -> str:
    """Ask the configured LLM for read-only assistance with the user's tasks."""
    if configuration_error := llm_configuration_error():
        return configuration_error

    try:
        response = OpenAI(
            api_key=os.environ[LLM_API_KEY_VARIABLE],
            base_url=os.environ[LLM_BASE_URL_VARIABLE],
        ).chat.completions.create(
            model=os.environ[LLM_MODEL_VARIABLE],
            messages=cast(Any, _build_messages(username, question, conversation)),
        )
    except (OpenAIError, ValueError) as error:
        return f"The task assistant request failed ({type(error).__name__})."

    choice = response.choices[0]
    if choice.finish_reason != "stop":
        return (
            "The task assistant returned an incomplete answer "
            f"({choice.finish_reason})."
        )

    return choice.message.content or ""
