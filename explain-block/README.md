# explain-block

A Zed task that turns the function (or selection, or line) under the cursor into a short
plain-language gist, so unfamiliar Rust or Go code stops being a black box.

## What it does

- Runs as a Zed task: `alt-shift-e` (or **task: spawn** → "explain block").
- Zed exports `ZED_FILE`, `ZED_ROW`, `ZED_SYMBOL`, `ZED_SELECTED_TEXT`, `ZED_WORKTREE_ROOT`
  into the task environment; the script reads those (or explicit flags for testing).
- Prints the gist in the terminal panel, rendered for readability: coloured header
  (`selection` / item name / `line`), accent `Not obvious:` / `Types:` headings, a coloured
  bullet marker, inline `code` spans coloured cyan (backticks removed), `guess:` bullets
  coloured yellow, and word-wrap to the terminal width with hanging indents. Set
  `NO_COLOR=1` to disable colours (wrapping stays).

### Resolution order (what gets explained)

1. **Selection present** (`ZED_SELECTED_TEXT` non-empty after strip) → explain the exact
   selection. If the selection can be located in the file, its enclosing item is sent as
   context only.
2. **No selection, cursor inside an item** → explain that whole item: function/method,
   struct, enum, trait, union, impl block, type alias, const, static, mod (Rust), or
   func, type, var, const (Go). Preceding doc comments and attributes are included.
3. **No selection, cursor not inside any item** (e.g. a `use`/`import` line, an attribute,
   a `mod` declaration) → explain the current line.
4. Line is blank/whitespace → `nothing to explain here`.

Guard: on the no-selection path, if `ZED_SYMBOL` (breadcrumb like `mod tests > fn foo`)
does not match the item at the row, the script prints `save the file and retry (...)` and
exits 1 — this catches a stale or unsaved buffer.

## Files

```
explain-block/explain-block   the script (Python 3, stdlib only)
explain-block/prompt.md       system prompt / output contract
explain-block/glossary.json   {"rust": {"?": "…"}, "go": {"defer": "…"}}  (starts {})
explain-block/README.md       this file
```

## Wiring into Zed (already done)

- `~/.local/bin/explain-block` → symlink to `~/dotfiles/explain-block/explain-block`
- `~/.config/zed/tasks.json` → symlink to `~/dotfiles/zed/tasks.json`:

```json
[
  {
    "label": "explain block",
    "command": "explain-block",
    "reveal": "always",
    "reveal_target": "dock",
    "hide": "never",
    "use_new_terminal": false,
    "allow_concurrent_runs": true,
    "save": "current"
  }
]
```

- `~/dotfiles/zed/keymap.json` binds `alt-shift-e` in the `Workspace` context to
  `["task::Spawn", { "task_name": "explain block", "reveal_target": "dock" }]`.

`save: "current"` makes Zed save the active buffer before the task runs. No `$ZED_*`
variables appear in the task template, which avoids Zed's "tasks with unavailable
variables are filtered out" behaviour and shell-quoting of multi-line selections.

## Testing manually

```sh
# from the shell, no selection: line is 1-based
ZED_FILE=path/to/file.rs ZED_ROW=42 ZED_SYMBOL='fn parse_config' explain-block

# or via flags
explain-block --file path/to/file.rs --row 42 --symbol 'fn parse_config'

# selection mode
explain-block --file path/to/file.rs --selected 'x?.y ?? z'
```

The script calls:

```
pi -p --no-session --no-builtin-tools --no-context-files \
   --provider openrouter --model deepseek/deepseek-v4.1-flash-1214 \
   --append-system-prompt <script_dir>/prompt.md -- "<message>"
```

with a 90 s timeout. No model tools are enabled, so the run cannot touch files.

## Glossary

`glossary.json` is keyed by language, then construct text:

```json
{ "rust": { "?": "if the value is an error, return it from the function" } }
```

An entry is included in the prompt only when its key appears as a substring of the block
being explained. Start with `{}` and add an entry each time an explanation leaves
something unexplained (target ≤30 entries).

## Notes / limits

- Rust and Go only (`.rs`, `.go`); anything else prints an unsupported-type error.
- v0 has no LSP fact sheet — the model reads the code, doc comment, and imports.
- The booleans are pragmatic: braces inside comments/strings are ignored by a small
  hand-written scanner (line comments, block comments, quoted strings, char literals,
  Go backtick strings, Rust raw strings).
