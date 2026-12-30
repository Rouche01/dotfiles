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

### Language-server fact sheet (v1)

Before calling the model the script spawns the language server for the file's language
and builds a `Fact sheet (from the language server)` section for the range:

- **Rust** → rust-analyzer: `textDocument/inlayHint` (inferred types for bindings and
  call arguments) + `textDocument/hover` on up to 16 identifiers (calls/methods first,
  then types) + `publishDiagnostics` for the range.
- **Go** → gopls: hover + diagnostics (gopls returns no inlay hints, so no types list).

Workdir: the language server is rooted at the **nearest `Cargo.toml` / `go.mod` walking up from
the file** — not at `ZED_WORKTREE_ROOT`. A monorepo worktree root may have
no manifest there; rust-analyzer then fails with `FetchWorkspaceError` and never publishes
diagnostics. `ZED_WORKTREE_ROOT` is only a fallback when no manifest is found.

Requirements: rust-analyzer is taken from Zed's download
(`~/Library/Application Support/Zed/languages/rust-analyzer/rust-analyzer-*`, newest first)
because the rustup proxy on PATH has no component installed; fallback is a `rust-analyzer`
on PATH that answers `--version`. gopls comes from PATH / `~/go/bin/gopls`.

Readiness: after `textDocument/didOpen` the client waits until diagnostics for the file
arrive **and** all `$/progress` work is idle (rust-analyzer primes its cache; fetching hints
during priming returns partial results — observed 0 → 5 → 0 → 29). Typical cold start:
~5 s Rust, ~1–2 s Go; the fact sheet adds that to the model call.

**Warm daemon (latency fix).** Starting rust-analyzer per call costs ~5 s cold and much
more while Zed's own rust-analyzer is busy, so the script keeps one language server alive
in a detached background daemon per (language, workdir):

- Socket: `$TMPDIR/explain-block-<uid>/<lang>-<hash(workdir)>.sock`; the first call spawns
  the daemon, later calls reuse it. Responses include the facts cache keyed by file text,
  so re-asking the same block is instant and editing the file triggers didClose/didOpen
  plus a fresh diagnostics wait.
- The daemon disables rust-analyzer's flycheck (`initializationOptions: {checkOnSave:
  false, check: {command: "off"}}`) — cargo check is slow and contends for the cargo lock.
  The daemon exits on its own after 30 min idle. A doc is marked open as soon as didOpen is
  sent, so a retry after a timeout waits again instead of sending a second didOpen
  (rust-analyzer logs `duplicate DidOpenTextDocument` and then never publishes diagnostics).
- If the daemon can't be reached at all, the script falls back to a one-shot server.

If no server answers (missing binary, server crash, 60 s timeout) the script prints
`language server unavailable: <reason> — not explaining`, with details (waited time,
whether diagnostics arrived, active progress tokens, server stderr tail), and exits 1 —
it does not fall back to a model-only answer. Typical warm call: ~0.1 s facts + the model
call (~3–7 s); first call for a project pays the rust-analyzer load once.

Progress: while waiting, the terminal shows a one-line spinner
(`⠋ reading types from the language server (3s)`, then `⠋ asking the model (2s)`), erased
before the result is printed. Only when stdout is a TTY; `NO_SPINNER=1` disables it.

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
