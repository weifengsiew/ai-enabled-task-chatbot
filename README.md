# Meow — AI-Enabled Task Chatbot

Meow is a conversational task manager for capturing, organizing, and retrieving everyday tasks—including to-dos,
deadlines, events, and recurring tasks. It combines explicit commands with an LLM-powered natural-language interface,
so users can manage their tasks without memorizing complex syntax.

## What you can do with Meow

Meow provides a conversational interface for creating, finding, and managing everyday tasks through the Streamlit app.

| Chat with Meow | Create tasks | Find and update tasks |
| --- | --- | --- |
| ![Chat with Meow](assets/cats/chat-cat.png) | ![Create a task](assets/cats/create-cat.png) | ![Find and update tasks](assets/cats/search-cat.png) |

Meow supports four task types:

| Todo | Deadline | Recurring task | Event |
| --- | --- | --- | --- |
| ![Create a todo](assets/cats/todo-cat.png) | ![Create a deadline](assets/cats/deadline-cat.png) | ![Create a recurring task](assets/cats/recurring-cat.png) | ![Create an event](assets/cats/event-cat.png) |

Watch Meow in action:

[![Watch the AI-Enabled Task Chatbot demo](https://img.youtube.com/vi/Bg8MmsV6iBM/hqdefault.jpg)](https://youtu.be/Bg8MmsV6iBM?is=1H__O-CL5IOFH3Sn)

## Setup and run `meow`

Meow requires Python 3.13 and uv. Meow AI turns on automatically after you
configure its endpoint, model, and API key; see the
[LLM setup instructions](STREAMLIT_USER_GUIDE.md#configure-the-api-key-and-start-meow-with-llm-assistance).

From the repository root, install dependencies:

```bash
uv sync
uv run python --version
```

Then start the Streamlit app:

```bash
uv run streamlit run src/meow/streamlit_application.py \
  --server.address 127.0.0.1 \
  --server.port 7860
```

Then open [http://127.0.0.1:7860](http://127.0.0.1:7860) in your browser.

To use the command-line interface instead, run:

```bash
uv run meow
```

## Project Motivation

This project explores how LLM-powered conversational interfaces can make everyday task management feel more natural, while Python keeps tasks structured and the codebase testable and easy to extend.

## Best Practices Highlights

- Object-oriented programming: Shared `Task` and `Command` base classes with subclasses for specific task and command types.
- Modular architecture:
  - Interface modules: `command_line_interface.py` and `streamlit_application.py` handle user interaction.
  - Command modules: `read_task_commands.py`, `add_task_commands.py`, and `modify_task_commands.py` handle task queries, creation, and updates.
  - Supporting modules: `parser.py` parses dates, times, and task numbers; `task.py` defines task types and their display and serialization; `tasks.py` manages per-user task storage.
  - AI integration: `task_assistant.py` connects the LLM to validated task tools and requires approval before task changes.
  - User management: `users.py` creates and authenticates locally stored user accounts.
  - Configuration: `configuration.py` loads non-secret settings from `config/app.toml` and environment overrides.
- Automated quality checks: GitHub Actions runs tests, ruff linting and formatting, and mypy type hint checking.
- Reproducible dependencies: `uv.lock` records dependency versions for consistent installs.

## Python Frameworks

<p align="center">
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white">
  <img alt="Streamlit" src="https://img.shields.io/badge/Streamlit-Application%20Interface-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white">
  <img alt="OpenAI" src="https://img.shields.io/badge/OpenAI-LLM%20Integration-412991?style=for-the-badge&logo=openai&logoColor=white">
  <img alt="uv" src="https://img.shields.io/badge/uv-Dependency%20Management-DE5FE9?style=for-the-badge">
  <img alt="pytest" src="https://img.shields.io/badge/pytest-Testing-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white">
  <img alt="Ruff" src="https://img.shields.io/badge/Ruff-Linting%20and%20Formatting-D7FF64?style=for-the-badge">
  <img alt="mypy" src="https://img.shields.io/badge/mypy-Type%20Checking-1674B8?style=for-the-badge">
  <img alt="GitHub Actions" src="https://img.shields.io/badge/GitHub%20Actions-CI-2088FF?style=for-the-badge&logo=githubactions&logoColor=white">
</p>

| Area | Python framework or tool |
| --- | --- |
| Application runtime | Python 3.13 |
| Command-line interface | Python standard library |
| Web application interface | Streamlit |
| LLM integration | OpenAI Python SDK, using an OpenAI-compatible endpoint |
| Dependency and environment management | uv |
| Automated testing | pytest |
| Linting and formatting | Ruff |
| Type checking | mypy |
| Continuous integration | GitHub Actions |

## Commands supported by the Meow CLI

| Command | Purpose |
| --- | --- |
| `todo <description> [/on YYYY-MM-DD]` | Add a todo, optionally scheduled for a date. |
| `deadline <description> /by YYYY-MM-DD [HHMM]` | Add a deadline; `/due` is also accepted. |
| `event <description> /from YYYY-MM-DD HHMM /to YYYY-MM-DD HHMM` | Add an event. |
| `recurring <description> /every <rule>` | Add a recurring task, such as `Wednesday at 21:00`. |
| `list` | List all saved tasks. |
| `due YYYY-MM-DD [HHMM]` | Find deadlines due on a date or at a time. |
| `find <text>` | Search task descriptions. |
| `filter <type>` | List tasks of one type: `todo`, `deadline`, `event`, or `recurring`. |
| `mark <number>` | Mark a task as done. |
| `unmark <number>` | Mark a task as incomplete. |
| `note <number> <note>` | Replace a task's note. |
| `delete <number>` | Delete a task. |
| `bye` | Exit the interactive session. |

## Example conversation in Meow CLI

```text
$ uv run meow
Hello! I'm meow. What needs doing?
> todo buy groceries
Added:
[T][ ]buy groceries
> deadline submit report /by 2026-10-10 1700
Added:
[D][ ]submit report (by: Oct 10 2026, 5pm)
> list
1. [T][ ]buy groceries
2. [D][ ]submit report (by: Oct 10 2026, 5pm)
That's 2 on your plate.
> mark 1
Done:
[T][X]buy groceries
> note 2 include the monthly figures
Noted:
[D][ ]submit report (by: Oct 10 2026, 5pm)
Note: include the monthly figures
> find report
1. [D][ ]submit report (by: Oct 10 2026, 5pm)
> filter todo
1. [T][ ]buy groceries
> bye
Later.
```

## Contributor workflow

1. Fork the repository on GitHub.
2. Clone your fork and open it in VS Code.
3. Create a branch for your changes.
4. Make your changes and run the project’s quality checks.
5. Commit and push your changes to your fork.
6. Open a pull request against the original repository.
7. Address review feedback and ensure required checks pass.
8. A maintainer merges the pull request after required approvals.

## Continuous Integration (CI) pipeline

GitHub Actions runs the project's formatting, linting, type-checking, and test checks on pushes
and pull requests.

To run the same checks locally:

```bash
uv sync --frozen
uv run ruff format --check .
uv run ruff check src tests
uv run mypy src tests
uv run pytest
```

## Architecture

### `src/meow/` file responsibilities

```text
src/meow/
├── __init__.py
│   └── Marks `meow` as a Python package.
├── configuration.py
│   └── Loads application settings and resolves configured resource paths.
├── command_line_interface.py
│   └── Starts the application, reads user input, and runs the command loop.
├── streamlit_application.py
│   └── Provides the authenticated web interface and conversational task workspace.
├── read_task_commands.py
│   └── Defines the command base class, command dispatcher, and read/control commands:
│       bye, list, due, find, and filter.
├── add_task_commands.py
│   └── Defines commands that create tasks:
│       todo, deadline, event, and recurring.
├── modify_task_commands.py
│   └── Defines commands that modify existing tasks:
│       mark, unmark, note, and delete.
├── parser.py
│   └── Provides shared parsing helpers for dates, times, and task numbers.
├── task.py
│   └── Defines the different kinds of tasks and how they are displayed and saved.
├── tasks.py
│   └── Manages each user's saved task list and JSON loading and saving.
├── task_assistant.py
│   └── Connects the LLM to task tools and handles approval for task changes.
└── users.py
    └── Creates and authenticates locally stored user accounts.
```

## How to add a new CLI command

Adding a CLI command is intentionally simple, taking just 7 steps:

### 1. Add a new command class

Create a subclass of `Command` in the appropriate module. For a command that reads tasks, use
`src/meow/read_task_commands.py`. For a command that creates a task, use
`src/meow/add_task_commands.py`. For a command that changes an existing task, use
`src/meow/modify_task_commands.py`.

The existing `CommandFilter` class illustrates the pattern:

```python
class CommandFilter(Command):
```

### 2. Add the command data in `__init__`

Store the command's keyword, usage text, regular-expression pattern, messages, and selected task
type as instance attributes:

```python
def __init__(self, task_type: str) -> None:
    self.command_keyword = "filter"
    self.command_usage = "filter <type>"
    self.command_pattern = re.compile(r"^filter\s+(.+)$")
    self.unmatched_command_pattern_message = f"Use: {self.command_usage}"
    self.no_matching_tasks_message = f'No tasks found of type "{task_type}".'
    self.task_type = task_type
```

### 3. Add `match_user_response_with_command_keyword`

This method does the quick routing check. It returns `True` for `filter` and `filter todo`,
so the dispatcher knows this command may be responsible for the input:

```python
@classmethod
def match_user_response_with_command_keyword(cls, user_response: str) -> bool:
    command = cls(TASK_TYPES[0])
    return user_response == command.command_keyword or user_response.startswith(
        f"{command.command_keyword} "
    )
```

### 4. Add `parse_user_response_with_command_pattern`

This method validates the complete input and accepts only the supported task types. Use `fullmatch`
so the whole response follows the command's syntax. Return `None` when the keyword does not match,
a usage message when the syntax or type is invalid, or a fully initialized command when parsing
succeeds:

```python
@classmethod
def parse_user_response_with_command_pattern(
    cls, user_response: str
) -> CommandFilter | str | None:
    if not cls.match_user_response_with_command_keyword(user_response):
        return None

    command = cls(TASK_TYPES[0])
    matched = command.command_pattern.fullmatch(user_response)
    if matched is None or matched.group(1) not in TASK_TYPES:
        return command.unmatched_command_pattern_message

    return cls(matched.group(1))
```

For `filter todo`, `matched.group(1)` is `todo`, so the returned command stores that value in
`self.task_type`.

### 5. Add `execute_command`

This method selects tasks whose `task_type` matches the requested type, numbers them for display,
and returns a no-match message when appropriate. A read-only command does not call `tasks.save()`:

```python
def execute_command(self, tasks: Tasks) -> str:
    matches = [task for task in tasks if task.task_type == self.task_type]
    if not matches:
        return self.no_matching_tasks_message

    numbered_tasks = _number_tasks_for_display(matches)
    return "\n".join(numbered_tasks)
```

### 6. Register new command class in `COMMAND_CLASSES`

Finally, register `CommandFilter` in the `COMMAND_CLASSES` tuple in
`src/meow/read_task_commands.py`, alongside the existing command classes. The dispatcher loops
through `COMMAND_CLASSES`, calls the keyword matcher, then calls the parser. Only the parsed
command's `execute_command` method reads the task collection; it does not change it.

### 7. Trigger CI and complete the pull request

Add or update the relevant user story, acceptance examples, and pytest coverage in
`docs/feature-acceptance.md`.

Add tests for each supported task type, a valid type with no matching tasks, and invalid filter
input to `tests/test_command_line_interface.py`.

Run the local CI checks listed above, then open a pull request and ensure the GitHub Actions
checks pass.
