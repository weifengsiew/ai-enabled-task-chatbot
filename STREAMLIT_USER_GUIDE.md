# Meow Streamlit User Guide

Meow is a local task manager with a browser interface.

## Start Meow

From the project directory, run:

```bash
uv run streamlit run src/meow/streamlit_application.py \
  --server.address 127.0.0.1 \
  --server.port 7860
```

Open [http://127.0.0.1:7860](http://127.0.0.1:7860). If port `7860` is busy,
replace the port with `7861` in the command and URL.

Meow is intended for local use. Do not expose it publicly.

## Cat-themed workspace

Meow uses friendly cat illustrations to make each workflow easier to recognize.
The illustrations are decorative and always paired with clear text labels.

| Workflow | Meow’s visual cue |
| --- | --- |
| Chat about task | <img src="assets/cats/chat-cat.png" alt="Chat cat with speech bubble" width="120"> |
| Create task | <img src="assets/cats/create-cat.png" alt="Cat painting a task" width="120"> |
| Search and update task | <img src="assets/cats/search-cat.png" alt="Detective cat with magnifying glass" width="120"> |
| View todo tasks | <img src="assets/cats/todo-cat.png" alt="Cat doing homework" width="120"> |
| View deadline tasks | <img src="assets/cats/deadline-cat.png" alt="Cat with a clock" width="120"> |
| View recurring tasks | <img src="assets/cats/recurring-cat.png" alt="Cat playing with a yarn ball" width="120"> |
| View event tasks | <img src="assets/cats/event-cat.png" alt="Cat in a suit and tie" width="120"> |

## Sign in or sign up

On the sign-in page:

- Enter your username and password.
- The sign-in password is visible while typing.
- Select **Sign up** to create a new account.

Sign-up usernames must be 3–32 characters and use only letters, numbers,
underscores, or hyphens. Passwords must contain at least 8 characters and
match their confirmation. New accounts are signed in automatically, and each
user has a private task list.

Configured users can be supplied before startup:

```bash
export MEOW_USERS="alice:choose-a-password,bob:choose-another-password"
```

Non-secret application settings are versioned in `config/app.toml`. To store
accounts and tasks somewhere other than its configured `data` directory, set:

```bash
export MEOW_DATA_DIR="/path/to/meow-data"
```

### Configure the API key and start Meow with LLM assistance

Meow reads the LLM settings from environment variables and does not load `.env`
files automatically. On macOS with the default Zsh shell, add them to
`~/.zshrc` so they remain available in future Terminal sessions:

```bash
nano ~/.zshrc
```

Add the following lines, replacing the placeholders with the base URL, model
name, and API key supplied by your LLM provider or administrator:

```bash
export MEOW_LLM_BASE_URL="https://your-llm-endpoint.example.com/v1"
export MEOW_LLM_MODEL="your-model-name"
export MEOW_LLM_API_KEY="your-api-key"
# Required for gpt-6-luna and gpt-5.6-luna tool calling:
export MEOW_LLM_REASONING_EFFORT="none"
```

Leave `MEOW_LLM_REASONING_EFFORT` unset for providers that do not accept that
parameter. When it is unset or empty, Meow omits it from model requests.

In Nano, press **Ctrl+O**, press **Enter** to save, then press **Ctrl+X** to
exit. If this Terminal window was already open before you edited `~/.zshrc`,
reload the configuration:

```bash
source ~/.zshrc
test -n "$MEOW_LLM_API_KEY" && echo "API key is set"
```

When you open a new Terminal window, macOS loads `~/.zshrc` automatically. Use
the command in [Start Meow](#start-meow), then open
[http://127.0.0.1:7860](http://127.0.0.1:7860) and sign in. Meow AI is enabled
automatically when the LLM configuration is detected. Go to **Chat about
task**, enter a message under **Chat with Meow**, and select **Send**.

Keep the API key out of source control; do not commit `~/.zshrc`. If the key is
ever exposed, rotate it and update the value in `~/.zshrc`. Meow sends the
signed-in user's task questions and requested tool results to the configured
endpoint only while handling a chat request.

## Workspace

After signing in, use the left navigation to select:

- **Chat about task** — ask Meow AI questions about your tasks.
- **Create task** — create a task with a guided form.
- **View task** — filter tasks by type.
- **Search and update task** — find, edit, complete, or delete a task.

The conversation panel shows your questions and Meow's responses. **Clear**
removes the displayed conversation without deleting saved tasks.

In **Chat about task**, ask a natural-language question such as “Which task
should I do next?” and select **Send**. If the required LLM configuration is
missing, **Send** is disabled and the missing environment variables are shown.
The AI assistant can propose a new todo, deadline, event, or weekly recurring
task from a natural-language request. It can also propose replacing the note on
an existing task, marking a task complete or incomplete, and permanently
deleting a task. Meow shows the exact change and does not save anything unless
you select **Confirm**. Select **Cancel** to reject the proposal. A deletion
proposal uses a stronger warning because it cannot be undone, while retaining
the same **Confirm** and **Cancel** controls. Event proposals require an end
later than their start. Recurring-task proposals support one weekday and an
optional time. Existing-task changes use the stable task ID shown by Meow. Note
replacement requires a non-empty replacement note; remove a note through
**Search and update task** instead. Other updates remain available through the
guided task workspaces.

## Create tasks

Select **Create task**, choose a type, and complete the fields shown for that
type:

- **Todo** — description and date.
- **Deadline** — description, date, and time.
- **Event** — description, start date/time, and end date/time.
- **Recurring** — description, day of week, and time. For example, choose
  Wednesday and 9:00 PM to create `every Wednesday at 21:00`.

Select **Save created task**. Only fields relevant to the selected task type
are displayed.

## View, search, and update tasks

Use **View task** to show only `todo`, `deadline`, `event`, or `recurring`
tasks.

Use **Search and update task** to search by:

`any`, `task`, `description`, `type`, `status`, `note`, `date`, or `recurrence`.

Select a result to open its update form. You can edit its fields, choose
**Mark done** or **Mark undone**, and select **Save updated task**. Date and
time fields use clickable pickers.

Every task has a stable ID shown in search results. Deleting another task does
not renumber or reuse existing IDs.

To delete a selected task, confirm the deletion and select **Delete**. The task
is removed from your saved task list and search results.

## Stop Meow

Select **Close Meow**, confirm the action, and Meow will stop the current local
server. Restart it from the terminal to use it again.

## Troubleshooting

- If the page does not load, confirm that the Streamlit process is still
  running in the terminal.
- If port `7860` is occupied, start Meow on another local port.
- If tasks appear missing, sign in with the same username and confirm the
  configured data directory or `MEOW_DATA_DIR` value.
- Stop the server with `Ctrl+C` in the terminal when necessary.
