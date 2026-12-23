# Plan Mode Extension

Read-only exploration mode for safe code analysis.

## Features

- **Built-in write tools disabled**: Disables edit/write while preserving other active tools
- **Bash allowlist**: Only read-only bash commands are allowed
- **Plan extraction**: Parses plan documents (frontmatter + markdown body) and legacy numbered `Plan:` lists
- **Progress tracking**: Widget shows completion status during execution
- **[DONE:n] markers**: Explicit step completion tracking
- **Session persistence**: State survives session resume
- **Plan files**: Save the full plan document in `.pi/plans/` and keep todo statuses in sync

## Commands

- `/plan` - Toggle plan mode
- `/todos` - Show current plan progress
- `/plan-save [name]` - Save the current plan to `.pi/plans/<name>.md` (defaults to the plan title, then session name or id)
- `/plan-load [name]` - Load a saved plan from `.pi/plans/` (pick from a list when no name is given) to refine or execute it
- `Ctrl+Alt+P` - Toggle plan mode (shortcut)

## Usage

1. Enable plan mode with `/plan` or `--plan` flag
2. Ask the agent to analyze code and create a plan
3. The agent should output a plain markdown plan document (no frontmatter):

```markdown
# Short Descriptive Title

## Goal

One or two sentences describing the overall change.

... reasoned explanation of the change, with optional subheadings ...

## Todos

- [ ] First step description
- [ ] Second step description
```

The document is plain markdown so Zed's preview renders it cleanly with no
metadata table at the top: the title is the `#` heading, the body opens with a
`Goal` (or `Overview`) section, and the rest is a reasoned explanation of the
feature grounded in the code — what exists today, the proposed change and why,
constraints, and risks. Subheadings are optional and chosen per feature. Todos
live in the body as a task list, which shows up as checkboxes, and are always
the last section of the document.

4. Choose "Execute the plan" (or "Save plan to file") when prompted
5. During execution, the agent marks steps complete with `[DONE:n]` tags
6. Progress widget shows completion status

### Saved plan files

Choosing **Save plan to file** (or running `/plan-save <name>`) writes the
full plan document to `.pi/plans/<slug>.md` in the current project, where
`<slug>` comes from the plan's `#` title (falling back to the session name or id).

Once a plan file exists, later plan revisions **upsert** it automatically —
choosing **Refine the plan** and sending a refinement rewrites the same file
with the new plan and todos (no need to pick "Save plan to file" again). If
the plan was auto-named and its title changes, the file is moved to the new
slug; an explicitly named file (`/plan-save my-plan`) keeps its path.

Refinement doesn't require the original plan-mode session: run
`/plan-load [name]` in any session to read a saved plan back into plan mode
(with its todos and progress restored), then pick **Refine the plan** or
**Execute the plan** from the dialog. The loaded file path is included in the
plan-mode context so the model reads and revises the saved plan.

In the pi TUI, **Refine the plan** opens a multiline editor. ACP clients such
as pi-acp don't support free-text dialogs, so there the option reads **Refine
the plan (type next message)**: plan mode stays active and you describe the
change in chat; the model then revises and saves the plan in place.

While executing, todo checkboxes are rewritten from `- [ ]` to `- [x]` so the
file tracks progress and survives the session. The file is updated through
the shared file-mutation queue, so it will not race with the built-in
`edit`/`write` tools.

## How It Works

### Plan Mode (Read-Only)
- Built-in edit/write tools disabled
- Other active tools remain available
- Bash commands filtered through allowlist
- Agent creates a plan without making changes

### Execution Mode
- Full tool access restored
- Agent executes steps in order
- `[DONE:n]` markers track completion
- Widget shows progress

### Command Allowlist

Safe commands (allowed):
- File inspection: `cat`, `head`, `tail`, `less`, `more`
- Search: `grep`, `find`, `rg`, `fd`
- Directory: `ls`, `pwd`, `tree`
- Git read: `git status`, `git log`, `git diff`, `git branch`
- Package info: `npm list`, `npm outdated`, `yarn info`
- System info: `uname`, `whoami`, `date`, `uptime`

Blocked commands:
- File modification: `rm`, `mv`, `cp`, `mkdir`, `touch`
- Git write: `git add`, `git commit`, `git push`
- Package install: `npm install`, `yarn add`, `pip install`
- System: `sudo`, `kill`, `reboot`
- Editors: `vim`, `nano`, `code`
