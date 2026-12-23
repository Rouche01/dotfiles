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
- `Ctrl+Alt+P` - Toggle plan mode (shortcut)

## Usage

1. Enable plan mode with `/plan` or `--plan` flag
2. Ask the agent to analyze code and create a plan
3. The agent should output a plan document with flat YAML frontmatter and a markdown body:

```markdown
---
name: Short Descriptive Title
overview: One or two sentences describing the overall change.
isProject: false
---

# Short Descriptive Title

## Todos

- [ ] First step description
- [ ] Second step description

## Goal

...

## Approach

...

## Phases

### Phase 1: ...
- ...

## Guardrails

- ...
```

The frontmatter is intentionally flat (single-line `key: value` pairs): Zed's
markdown preview renders flat frontmatter as a metadata table, but falls back
to a raw code block if it contains nested values. Todos live in the body as a
task list, which shows up as checkboxes. After `## Todos`, the body is a
reasoned explanation of the feature grounded in the code — what exists today,
the proposed change and why, constraints, and risks. Subheadings are optional
and chosen per feature.

4. Choose "Execute the plan" (or "Save plan to file") when prompted
5. During execution, the agent marks steps complete with `[DONE:n]` tags
6. Progress widget shows completion status

### Saved plan files

Choosing **Save plan to file** (or running `/plan-save <name>`) writes the
full plan document to `.pi/plans/<slug>.md` in the current project, where
`<slug>` comes from the plan's `name` (falling back to the session name or id).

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
