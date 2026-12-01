# Feature Acceptance and Test Coverage

This document is the source of truth for Meow's current user stories, acceptance
examples, and automated-test coverage. Update it whenever behavior is added,
changed, or removed.

Coverage labels:

- **Covered** — an automated test directly exercises the acceptance example.
- **Partial** — related behavior is tested, but the complete example is not.
- **Gap** — the behavior is implemented but has no direct automated test.

Test references use pytest node names in the form
`tests/test_file.py::test_name`.

## Authentication and user isolation

### US-AUTH-1 — Sign in

As a user, I want to sign in with configured or registered credentials so that
I can access my own workspace.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AUTH-1 | Given a configured account, when the correct password is supplied, then authentication succeeds; when a wrong password is supplied, it fails. | Covered | `tests/test_streamlit_app.py::test_configured_user_authentication` |
| AUTH-2 | Given an account created through signup storage, when its credentials are supplied, then authentication succeeds. | Covered | `tests/test_streamlit_app.py::test_signup_account_authentication` |
| AUTH-3 | Given a username that is too short, empty, or contains unsupported punctuation or spaces, when it is validated, then it is rejected. | Covered | `tests/test_streamlit_app.py::test_invalid_usernames_are_rejected` |
| AUTH-4 | Given a username containing permitted letters, numbers, hyphens, or underscores, when it is validated, then it is accepted. | Covered | `tests/test_streamlit_app.py::test_valid_username_is_accepted` |
| AUTH-5 | Given the signup form, when passwords are too short, do not match, or the username is already used, then account creation is rejected with an explanation. | Gap | — |

### US-AUTH-2 — Keep users' tasks separate

As an authenticated user, I want every operation scoped to my account so that
another user's tasks cannot be read or changed.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| SCOPE-1 | Given Alice runs a task command, when it saves a task, then Alice receives it and Bob does not. | Covered | `tests/test_streamlit_app.py::test_streamlit_command_execution_is_user_scoped` |
| SCOPE-2 | Given Alice and Bob have different tasks, when Alice's agent lists tasks, then only Alice's task data is returned. | Covered | `tests/test_task_assistant.py::test_llm_runs_list_tasks_for_authenticated_user` |
| SCOPE-3 | Given Alice has a pending write action, when Bob attempts to approve it, then no task is created for either user. | Covered | `tests/test_task_assistant.py::test_pending_create_todo_cannot_cross_user_sessions` |

## CLI task management

### US-CLI-1 — Create and list tasks

As a CLI user, I want to create each supported task type and list my tasks so
that I can maintain one structured task collection.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| CLI-CREATE-1 | Given valid todo, deadline, event, and recurring commands, when they run, then each task is added and `list` displays all of them with the correct details. | Covered | `tests/test_command_line_interface.py::test_adding_and_listing`; `tests/test_command_line_interface.py::test_list_command_executes_before_cli_formatting`; `tests/test_command_line_interface.py::test_scheduled_commands_execute_before_interface_formatting` |
| CLI-CREATE-2 | Given a todo with `/on YYYY-MM-DD`, when it is saved and loaded, then its date is preserved and displayed. | Covered | `tests/test_command_line_interface.py::test_todo_date_is_parsed_and_persisted`; `tests/test_command_line_interface.py::test_todo_command_executes_before_interface_formatting` |
| CLI-CREATE-3 | Given a deadline using the supported `/due` alias, when it runs, then the deadline is created. | Covered | `tests/test_command_line_interface.py::test_deadline_due_alias_is_accepted` |
| CLI-CREATE-4 | Given a weekday and time selected for a recurring task, when its normalized rule is saved, then both values are displayed. | Covered | `tests/test_streamlit_app.py::test_streamlit_recurrence_rule_uses_selected_day_and_time` |

### US-CLI-2 — Find relevant tasks

As a CLI user, I want to query tasks by due date, description, or type so that
I can locate the tasks I need.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| CLI-READ-1 | Given deadlines at different times, when `due` is used with a date or a date and time, then only matching deadlines are returned. | Covered | `tests/test_command_line_interface.py::test_due_queries_by_date_and_time` |
| CLI-READ-2 | Given matching and non-matching due dates, when `due` runs, then results or the no-match message are returned without changing tasks. | Covered | `tests/test_command_line_interface.py::test_deadline_parsing_and_due` |
| CLI-READ-3 | Given mixed task types, when `filter <type>` runs, then only that type is returned, including a clear empty result. | Covered | `tests/test_command_line_interface.py::test_filter_by_task_type` |
| CLI-READ-4 | Given task descriptions with different casing, when `find <text>` runs, then case-insensitive partial description matches are returned and notes are excluded. | Covered | `tests/test_command_line_interface.py::test_find`; `tests/test_command_line_interface.py::test_find_command_executes_before_interface_formatting` |

### US-CLI-3 — Update and delete tasks

As a CLI user, I want to change completion, replace notes, and delete tasks so
that the task list stays current.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| CLI-WRITE-1 | Given saved tasks, when `mark`, `unmark`, and `note` run, then completion and note values change and appear in `list`. | Covered | `tests/test_command_line_interface.py::test_marking_unmarking_noting_and_deleting`; `tests/test_command_line_interface.py::test_note_command_executes_before_interface_formatting`; `tests/test_command_line_interface.py::test_completion_commands_execute_before_interface_formatting` |
| CLI-WRITE-2 | Given a saved task, when `delete` runs, then it is removed and the displayed task numbers are compacted. | Covered | `tests/test_command_line_interface.py::test_marking_unmarking_noting_and_deleting`; `tests/test_command_line_interface.py::test_delete_command_executes_before_interface_formatting` |

### US-CLI-4 — Reject invalid commands safely

As a CLI user, I want malformed commands explained without changing stored
tasks so that input mistakes are recoverable.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| CLI-VALID-1 | Given missing arguments, unknown commands, invalid task types, invalid dates, or out-of-range times, when the command runs, then usage guidance is returned and storage remains unchanged. | Covered | `tests/test_command_line_interface.py::test_invalid_inputs` |

### US-DATA-1 — Persist tasks

As a user, I want tasks and their changes to survive later sessions so that my
workspace is durable.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| DATA-1 | Given no data directory, when Meow starts, then it creates an empty task store. | Covered | `tests/test_command_line_interface.py::test_saving_and_loading` |
| DATA-2 | Given created, updated, and deleted tasks, when a later session loads them, then the saved state is reconstructed and remains queryable. | Covered | `tests/test_command_line_interface.py::test_saving_and_loading` |
| DATA-3 | Given legacy records without stable IDs or with duplicate IDs, when they load, then Meow assigns unique stable IDs and persists them. | Gap | — |

## Streamlit workspace

### US-UI-1 — Use a consistent accessible workspace

As a Streamlit user, I want recognizable workflows and a usable light/dark
theme so that I can navigate Meow comfortably.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| UI-1 | Given the theme stylesheet, when it loads, then the shared palette and dark-mode rules are present. | Covered | `tests/test_streamlit_app.py::test_cat_theme_defines_shared_light_and_dark_palette` |
| UI-2 | Given the configured workflows and task types, when their headers render, then each has a local illustration asset. | Covered | `tests/test_streamlit_app.py::test_cat_theme_has_an_illustration_for_each_workflow_and_task_type` |
| UI-3 | Given a signed-in user, when navigation buttons are selected, then Chat, Create, View, Search/Update, and Close workflows open correctly. | Gap | — |
| UI-4 | Given the close workflow, when the user confirms closure, then the application displays its closed state and requests shutdown. | Gap | — |

### US-UI-2 — Create, view, search, and update through forms

As a Streamlit user, I want guided controls for task operations so that I do
not need to remember CLI syntax.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| UI-TASK-1 | Given a query and supported attribute, when search matching runs, then description and task metadata can be matched. | Covered | `tests/test_streamlit_app.py::test_task_search_matches_supported_attributes` |
| UI-TASK-2 | Given the Create form for each task type, when valid values are submitted, then the corresponding task is saved and displayed. | Partial | Recurrence normalization is tested by `tests/test_streamlit_app.py::test_streamlit_recurrence_rule_uses_selected_day_and_time`; full form flows are not. |
| UI-TASK-3 | Given saved tasks, when View filters by type, then the matching tasks and stable IDs are displayed. | Gap | — |
| UI-TASK-4 | Given search results, when a task is edited, completed, or given a note, then the selected task is updated and saved. | Gap | — |
| UI-TASK-5 | Given a selected task, when deletion is confirmed, then the task is removed and stale search/conversation state is cleared. | Gap | — |

## AI agent

### US-AGENT-1 — Configure and access chat

As a user, I want chat availability to reflect the LLM configuration so that I
receive clear setup guidance instead of a failed request.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-CONFIG-1 | Given missing endpoint, key, or model variables, when chat renders or an assistant request starts, then Send is disabled or the missing variables are reported. | Covered | `tests/test_streamlit_app.py::test_chat_send_is_disabled_when_llm_configuration_is_missing`; `tests/test_task_assistant.py::test_llm_reports_missing_configuration` |
| AGENT-CONFIG-2 | Given endpoint, key, and model variables plus an obsolete API-style variable, when configuration is checked, then the obsolete variable is ignored. | Covered | `tests/test_task_assistant.py::test_llm_configuration_ignores_obsolete_api_style` |
| AGENT-CONFIG-3 | Given configured chat, when the workspace renders, then it exposes one AI input and Send action without legacy command-submit controls. | Covered | `tests/test_streamlit_app.py::test_chat_workspace_is_ai_only` |
| AGENT-CONFIG-4 | Given `MEOW_LLM_REASONING_EFFORT=none`, when an initial or resumed agent request is sent, then both requests include `reasoning_effort="none"`; when the variable is unset, the parameter is omitted. | Covered | `tests/test_task_assistant.py::test_reasoning_effort_is_sent_on_initial_and_resumed_requests`; omission is covered by `tests/test_task_assistant.py::test_llm_advertises_read_tools_and_uses_configured_openai_endpoint` |

### US-AGENT-2 — Retrieve tasks with read tools

As an authenticated user, I want Meow to choose read-only task tools so that it
can answer natural-language questions from my saved data.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-READ-1 | Given a configured provider and conversation history, when a request is sent, then the model receives the configured endpoint/model, limited recent history, and the nine supported task-tool schemas without all tasks being injected into the prompt. | Covered | `tests/test_task_assistant.py::test_llm_advertises_read_tools_and_uses_configured_openai_endpoint` |
| AGENT-READ-2 | Given saved tasks for multiple users, when the model requests `list_tasks`, then the authenticated user's task records are returned with tool-call correlation. | Covered | `tests/test_task_assistant.py::test_llm_runs_list_tasks_for_authenticated_user` |
| AGENT-READ-3 | Given saved tasks and a case-insensitive query, when `find_tasks` runs, then only matching descriptions are returned. | Covered | `tests/test_task_assistant.py::test_llm_runs_find_tasks_with_validated_arguments` |

### US-AGENT-3 — Handle tool and model failures safely

As a user, I want malformed tool requests and incomplete model responses handled
without crashes or misleading answers.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-SAFE-1 | Given an unknown tool, malformed JSON, missing argument, extra argument, or wrong argument type, when execution is attempted, then a readable error is returned instead of raising. | Covered | `tests/test_task_assistant.py::test_tool_failures_are_returned_as_readable_messages` |
| AGENT-SAFE-2 | Given a model that repeatedly requests tools, when it exceeds the configured round limit, then the harness stops with a user-facing limit response. | Covered | `tests/test_task_assistant.py::test_llm_stops_after_tool_round_limit` |
| AGENT-SAFE-3 | Given a model response with a non-stop finish reason, when it is handled, then truncated content is not presented as complete. | Covered | `tests/test_task_assistant.py::test_llm_does_not_return_incomplete_response` |
| AGENT-SAFE-4 | Given a provider exception containing diagnostic details, when it is handled, then the UI response remains sanitized while the terminal log contains the diagnostic without the API key. | Covered | `tests/test_task_assistant.py::test_provider_error_is_logged_while_ui_response_stays_sanitized` |
| AGENT-SAFE-5 | Given empty choices, an empty final answer, or an oversized tool result, when it is handled, then Meow returns a bounded user-facing failure. | Gap | — |
| AGENT-SAFE-6 | Given a response containing a write call plus other parallel calls, when it is handled, then the batch is rejected and the write is not executed. | Gap | — |

### US-AGENT-4 — Create a todo with approval

As an authenticated user, I want Meow to propose a todo from natural language
and wait for my decision so that no task is changed without my approval.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-TODO-1 | Given a valid `create_todo` request, when the model proposes it, then its exact description and optional date are shown and storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_create_todo_waits_for_user_approval` |
| AGENT-TODO-2 | Given a pending todo in Chat, when Confirm is selected, then exactly one todo is saved. | Covered | `tests/test_streamlit_app.py::test_chat_create_todo_requires_confirmation` |
| AGENT-TODO-3 | Given a pending todo, when the user approves or declines it, then only approval saves the todo and the agent resumes with the decision result. | Covered | `tests/test_task_assistant.py::test_create_todo_respects_user_decision` |
| AGENT-TODO-4 | Given an already handled pending action, when it is submitted again, then it cannot create a duplicate task. | Covered | `tests/test_task_assistant.py::test_approved_create_todo_cannot_be_replayed` |
| AGENT-TODO-5 | Given an invalid calendar date, when `create_todo` is prepared, then it is rejected before approval and storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_invalid_create_todo_date_is_not_offered_for_approval` |
| AGENT-TODO-6 | Given an approved todo with a date, when it is saved and reloaded, then the proposed date is preserved. | Partial | Date persistence is covered for command-created todos, but not through the approved agent flow. |
| AGENT-TODO-7 | Given a pending todo in Chat, when Cancel is selected, then the UI saves nothing and displays the agent's final response. | Partial | Core rejection is covered by `test_create_todo_respects_user_decision`; the Cancel button path is not exercised end to end. |

### US-AGENT-5 — Create scheduled tasks with approval

As an authenticated user, I want Meow to propose deadlines and events from
natural language and wait for my decision so that scheduled tasks are accurate
and remain under my control.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-SCHEDULE-1 | Given an agent request, when the system prompt is built, then it includes the server's current local date so relative date requests can be resolved. | Covered | `tests/test_task_assistant.py::test_llm_advertises_read_tools_and_uses_configured_openai_endpoint` |
| AGENT-SCHEDULE-2 | Given a valid deadline with a date and optional time, when the model proposes it, then the exact description and timing are shown and storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_create_deadline_waits_for_confirmation_and_persists_timing`; `tests/test_task_assistant.py::test_create_deadline_accepts_a_date_without_time` |
| AGENT-SCHEDULE-3 | Given a pending timed deadline, when the user approves it, then exactly one deadline is saved and its date and time survive reloading. | Covered | `tests/test_task_assistant.py::test_create_deadline_waits_for_confirmation_and_persists_timing` |
| AGENT-SCHEDULE-4 | Given a valid event, when the model proposes it, then the exact description, start, and end are shown and storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_create_event_waits_for_confirmation_and_persists_timing` |
| AGENT-SCHEDULE-5 | Given a pending event, when the user approves it, then exactly one event is saved and its start and end survive reloading. | Covered | `tests/test_task_assistant.py::test_create_event_waits_for_confirmation_and_persists_timing` |
| AGENT-SCHEDULE-6 | Given an invalid deadline date/time, invalid event date/time, or an event ending no later than it starts, when the tool call is prepared, then it is rejected before approval and storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_invalid_scheduled_task_arguments_are_rejected_before_approval` |
| AGENT-SCHEDULE-7 | Given a pending deadline or event, when the user declines it, then nothing is saved and the agent receives the denial. | Partial | The shared approval harness is covered by `test_create_todo_respects_user_decision`; each scheduled tool's decline path is not exercised directly. |
| AGENT-SCHEDULE-8 | Given a handled or cross-user scheduled-task proposal, when execution is attempted, then it cannot be replayed or approved by another user. | Partial | The shared harness is covered by `test_approved_create_todo_cannot_be_replayed` and `test_pending_create_todo_cannot_cross_user_sessions`; each scheduled tool is not exercised directly. |

### US-AGENT-6 — Create a weekly recurring task with approval

As an authenticated user, I want Meow to propose a weekly recurring task and
wait for my decision so that repeating work is scheduled intentionally.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-RECUR-1 | Given a valid description, weekday, and optional time, when the model proposes a recurring task, then the exact weekly rule is shown and storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_create_recurring_task_waits_for_confirmation_and_persists_rule`; `test_create_recurring_task_accepts_a_weekday_without_time` |
| AGENT-RECUR-2 | Given a pending weekly recurring task, when the user approves it, then exactly one recurring task is saved and its normalized weekday/time rule survives reloading. | Covered | `tests/test_task_assistant.py::test_create_recurring_task_waits_for_confirmation_and_persists_rule` |
| AGENT-RECUR-3 | Given an unsupported weekday or invalid time, when the tool call is prepared, then it is rejected before approval and storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_invalid_recurring_task_arguments_are_rejected_before_approval` |
| AGENT-RECUR-4 | Given a daily, monthly, or other unsupported recurrence request, when the agent responds, then it does not invent a weekly rule. | Gap | — |
| AGENT-RECUR-5 | Given a pending recurring task, when the user declines, replays, or crosses user sessions, then no unauthorized task is saved. | Partial | The generic approval harness is covered by the todo approval tests; this tool's paths are not exercised directly. |

### US-AGENT-7 — Replace a task note with approval

As an authenticated user, I want Meow to propose replacing an existing task's
note and wait for my decision so that task details cannot change accidentally.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-NOTE-1 | Given the user identifies a task by description, when the stable ID is unknown, then the agent can call `find_tasks` before proposing `replace_task_note`. | Covered | `tests/test_task_assistant.py::test_find_then_replace_note_waits_for_confirmation_and_persists`; stable-ID resolution is covered by `tests/test_command_line_interface.py::test_tasks_resolve_stable_ids_to_cli_positions` |
| AGENT-NOTE-2 | Given a valid stable task ID and non-empty note, when the model proposes replacement, then the confirmation identifies the task and complete new note while storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_find_then_replace_note_waits_for_confirmation_and_persists` |
| AGENT-NOTE-3 | Given a pending note replacement, when the user approves it, then only the note changes and the replacement survives reloading. | Covered | `tests/test_task_assistant.py::test_find_then_replace_note_waits_for_confirmation_and_persists` |
| AGENT-NOTE-4 | Given a pending note replacement, when the user declines it, then the existing note is preserved and the agent receives the denial. | Covered | `tests/test_task_assistant.py::test_declined_note_replacement_preserves_existing_note` |
| AGENT-NOTE-5 | Given a non-positive/wrong-type ID, blank/oversized note, or ID absent from the authenticated user's tasks, when the call is prepared, then it is rejected before approval and the task remains unchanged. | Covered | `tests/test_task_assistant.py::test_invalid_note_replacement_is_rejected_before_approval` |
| AGENT-NOTE-6 | Given the target task disappears after proposal, when approval is attempted, then task existence is rechecked and the stale change fails safely. | Covered | `tests/test_task_assistant.py::test_note_replacement_fails_safely_if_task_disappears_before_approval` |
| AGENT-NOTE-7 | Given a pending note replacement, when it is replayed or moved across user sessions, then it cannot change a task. | Partial | The generic approval harness is covered by the todo approval tests; this tool's paths are not exercised directly. |
| AGENT-NOTE-8 | Given the user asks to remove a note, when the agent responds, then it directs the user to the guided update workspace rather than submitting an empty replacement. | Gap | — |

### US-AGENT-8 — Change task completion with approval

As an authenticated user, I want Meow to propose completing or reopening an
existing task and wait for my decision so that its status changes intentionally.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-COMPLETE-1 | Given the user identifies a task by description, when its stable ID is unknown, then the agent can call `find_tasks` before proposing `mark_task` or `unmark_task`. | Covered | `tests/test_task_assistant.py::test_find_then_mark_task_waits_for_confirmation_and_persists` |
| AGENT-COMPLETE-2 | Given an incomplete task, when `mark_task` is proposed, then the confirmation identifies the task and complete state while storage remains unchanged until approval. | Covered | `tests/test_task_assistant.py::test_find_then_mark_task_waits_for_confirmation_and_persists` |
| AGENT-COMPLETE-3 | Given an approved `mark_task` or `unmark_task`, when the action runs, then only the target task's completion state changes and survives reloading. | Covered | `tests/test_task_assistant.py::test_find_then_mark_task_waits_for_confirmation_and_persists`; `tests/test_task_assistant.py::test_unmark_task_can_reopen_a_completed_task` |
| AGENT-COMPLETE-4 | Given a pending completion change, when the user declines it, then the current state is preserved and the agent receives the denial. | Covered | `tests/test_task_assistant.py::test_declined_mark_task_preserves_current_state` |
| AGENT-COMPLETE-5 | Given an invalid or absent task ID, an unexpected argument, or a redundant state, when `mark_task` or `unmark_task` is prepared, then it is rejected before approval and the task remains unchanged. | Covered | `tests/test_task_assistant.py::test_invalid_mark_or_unmark_is_rejected_before_approval` |
| AGENT-COMPLETE-6 | Given the target state changes after proposal, when approval is attempted, then the current state is rechecked and the stale change fails safely. | Covered | `tests/test_task_assistant.py::test_mark_task_fails_if_state_changes_before_approval` |
| AGENT-COMPLETE-7 | Given a pending completion change, when it is replayed or moved across user sessions, then it cannot change a task. | Partial | The generic approval harness is covered by the todo approval tests; this tool's paths are not exercised directly. |

### US-AGENT-9 — Permanently delete a task with approval

As an authenticated user, I want Meow to strongly confirm permanent task
deletion so that I understand the consequence before the task is removed.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| AGENT-DELETE-1 | Given the user identifies a task by description, when its stable ID is unknown, then the agent can call `find_tasks` before proposing `delete_task`. | Covered | `tests/test_task_assistant.py::test_find_then_delete_waits_for_confirmation_and_preserves_other_ids` |
| AGENT-DELETE-2 | Given a valid target, when deletion is proposed, then a strong irreversible warning identifies the exact task and storage remains unchanged. | Covered | `tests/test_task_assistant.py::test_find_then_delete_waits_for_confirmation_and_preserves_other_ids`; `tests/test_streamlit_app.py::test_chat_delete_uses_danger_message_and_clears_stale_search_state` |
| AGENT-DELETE-3 | Given a destructive proposal in Chat, when it is rendered, then the controls remain labelled `Confirm` and `Cancel`. | Covered | `tests/test_streamlit_app.py::test_chat_delete_uses_danger_message_and_clears_stale_search_state` |
| AGENT-DELETE-4 | Given an approved deletion, when the action runs, then only the stable-ID target is removed, other IDs remain unchanged, and stale search selection is cleared. | Covered | `tests/test_task_assistant.py::test_find_then_delete_waits_for_confirmation_and_preserves_other_ids`; `tests/test_streamlit_app.py::test_chat_delete_uses_danger_message_and_clears_stale_search_state` |
| AGENT-DELETE-5 | Given a pending deletion, when the user declines it, then the task is preserved and the agent receives the denial. | Covered | `tests/test_task_assistant.py::test_declined_delete_preserves_task` |
| AGENT-DELETE-6 | Given an invalid or absent stable ID, when deletion is prepared, then it is rejected before confirmation and no task is removed. | Covered | `tests/test_task_assistant.py::test_invalid_delete_is_rejected_before_confirmation` |
| AGENT-DELETE-7 | Given the target disappears after proposal, when approval is attempted, then existence is rechecked and deletion fails safely. | Covered | `tests/test_task_assistant.py::test_delete_fails_safely_if_task_disappears_before_approval` |
| AGENT-DELETE-8 | Given a pending deletion, when it is replayed or moved across user sessions, then it cannot remove a task. | Partial | The generic approval harness is covered by the todo approval tests; this tool's paths are not exercised directly. |

## Versioned configuration

### US-CONFIG-1 — Keep operational defaults version controlled

As a maintainer, I want non-secret settings and prompts loaded from versioned
configuration so that deployments are reproducible and secrets remain external.

| ID | Acceptance example | Coverage | Automated test |
| --- | --- | --- | --- |
| CONFIG-1 | Given `config/app.toml`, when configuration loads, then storage, LLM history/tool limits, authentication limits, prompt paths, theme, assets, and shutdown defaults have the expected values. | Covered | `tests/test_configuration.py::test_application_configuration_loads_versioned_defaults` |
| CONFIG-2 | Given the configured prompt fragments, when the assistant prompt is assembled, then role, tool/context, command, and style instructions remain in order. | Covered | `tests/test_task_assistant.py::test_task_assistant_prompt_components_are_assembled_in_order` |
| CONFIG-3 | Given `MEOW_DATA_DIR`, when storage configuration is read, then the environment path overrides the versioned default. | Covered | `tests/test_configuration.py::test_environment_overrides_data_directory` |

## Current coverage gaps

The highest-value missing automated checks are:

1. Full Streamlit signup validation, guided creation, viewing, updating, and
   deletion workflows.
2. Legacy and duplicate task-ID migration.
3. Empty provider responses and tool-result truncation.
4. Parallel write-call rejection.
5. Agent-created todo date persistence and the Streamlit Cancel path.
6. A real-provider smoke test. The deterministic suite mocks the
   OpenAI-compatible endpoint and therefore does not verify a deployed model's
   tool-selection quality or provider-specific compatibility.

## Maintenance checklist

For each behavior change:

1. Add or update its user story and acceptance examples here.
2. Mark each example **Gap** before implementation.
3. Add the narrowest useful test and record its pytest node name.
4. Change the label to **Covered** only when the complete example is exercised.
5. Run the repository's full CI commands and report their results.
