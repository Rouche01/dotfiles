# explain-block

A Zed task that turns the function (or selection, or line) under the cursor into a short
plain-language gist, so unfamiliar Rust, Go, Python or JavaScript/TypeScript code stops being
a black box.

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
- **Python** → basedpyright: inlay hints + hover + diagnostics. Always a direct server
  inside our warm daemon — basedpyright is **not lspmux-compatible** (it emits
  `window/logMessage` before the initialize response and lspmux's server handshake rejects
  that: "first server message was not initialize response").
- **JavaScript / TypeScript** → vtsls: inlay hints + hover + diagnostics when present.
  vtsls returns no inlay hints unless TypeScript settings are supplied — the tool answers
  its `workspace/configuration` request with `typescript.inlayHints.*` enabled
  (`LSP_CONFIGURATION` in `languages/javascript.py`). vtsls does **not** publish
  diagnostics for clean files, so readiness uses a hover probe (`PROBE_READINESS`) instead
  of waiting for `publishDiagnostics`; the `Diagnostics:` section is omitted when none
  arrive. Shares vtsls with Zed through lspmux when the env switch is on (see below).
  Language ids: `.js/.mjs/.cjs` → javascript, `.jsx` → javascriptreact, `.ts/.mts/.cts` →
  typescript, `.tsx` → typescriptreact (all one module).

Workdir: the language server is rooted at the **nearest project marker walking up from
the file**, or at `ZED_WORKTREE_ROOT` when that is a project root. Markers: `Cargo.toml`
(Rust), `go.mod` (Go), `pyproject.toml` / `pyrightconfig.json` / `setup.py` /
`setup.cfg` / `requirements.txt` (Python), `tsconfig.json` / `jsconfig.json` /
`package.json` (JS/TS). A monorepo worktree root may have no manifest there; rust-analyzer
then fails with `FetchWorkspaceError` and never publishes diagnostics. JS/TS
(`WORKTREE_ROOT_OK`) accept any existing `ZED_WORKTREE_ROOT` — vtsls handles a monorepo
root fine, and using the same root as Zed is what lets lspmux share one vtsls instance.

Requirements: rust-analyzer is taken from Zed's download
(`~/Library/Application Support/Zed/languages/rust-analyzer/rust-analyzer-*`, newest first)
because the rustup proxy on PATH has no component installed; fallback is a `rust-analyzer`
on PATH that answers `--version`. gopls comes from PATH / `~/go/bin/gopls`. basedpyright is
taken from Zed's download (`~/Library/Application Support/Zed/languages/basedpyright/
node_modules/basedpyright/langserver.index.js`) and launched with **Zed's bundled Node**
(`<zed>/node/*/bin/node --stdio`) — the task login shell's `node` may be an old nvm default;
fallbacks are `basedpyright-langserver` / `pyright-langserver` on PATH. vtsls is taken
from Zed's download (`~/Library/Application Support/Zed/languages/vtsls/node_modules/
@vtsls/language-server/bin/vtsls.js`) with **Zed's bundled Node**; fallback is
`typescript-language-server --stdio` on PATH.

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

### Sharing the language server with Zed (opt-in)

Set `EXPLAIN_BLOCK_USE_LSPMUX=1` (already in `zed/tasks.json` `env`) to share the
language server with Zed instead of spawning a private one:

- **Rust** — routed through **lspmux** (formerly `ra-multiplex`), a proxy that lets
  several LSP clients share one rust-analyzer instance per workspace.
- **JavaScript / TypeScript** — routed through **lspmux** too: the `zed-vtsls` wrapper
  (`dotfiles/bin/zed-vtsls`, symlinked to `~/.local/bin/zed-vtsls`) resolves Zed's bundled
  node + `…/languages/vtsls/…/bin/vtsls.js` dynamically, so Zed updates don't break the
  `--server-path`. Zed's `lsp.vtsls.binary` uses the same lspmux client + wrapper string,
  and its `lsp.vtsls.settings` carry the same TypeScript inlay-hint settings so a
  Zed-created shared instance also returns hints. Shared readiness uses the same probe as
  Rust (hover probes / diagnostics; `didOpen`+`didChange` workaround for lspmux's
  suppressed duplicate opens).
- **Go** — uses gopls' own daemon mode, `gopls -remote=auto` on both sides; one shared
  gopls daemon, and each client gets its own gopls session (documents and diagnostics
  behave normally). No third-party tool needed. If gopls lacks `-remote`, it falls back
  to a private gopls.
- **Python** — always direct (see above; basedpyright does not survive lspmux's
  handshake).

If the env var is unset, or lspmux is missing / its server is not running (Rust/JS/TS) or
gopls has no `-remote` (Go), the tool falls back to the direct server path above. The
daemon socket key includes the full server command, so `direct`, `lspmux` and
`gopls -remote` daemons never collide.

Setup (already done on this machine):

- `cargo install lspmux`; config at `~/Library/Application Support/lspmux/config.toml`
  (dotfiles `lspmux/config.toml`) with `pass_environment = []` so the GUI (Zed) and the
  login-shell task produce the same `(workspace, env)` signature and share one instance.
- `lspmux server` runs as the LaunchAgent `dev.lspmux.server` (dotfiles
  `lspmux/dev.lspmux.server.plist` → `~/Library/LaunchAgents/`), with a PATH that includes
  cargo so the shared server can find `cargo`/`rustc`.
- Zed `lsp.rust-analyzer.binary` = `~/.cargo/bin/lspmux` with args
  `client --server-path ~/.local/bin/zed-rust-analyzer`. That wrapper (`dotfiles/bin/zed-rust-analyzer`)
  execs the newest rust-analyzer binary Zed has downloaded, so **Zed updating rust-analyzer
  does not break anything** — no path is pinned to a dated binary. `find_rust_analyzer()`
  in the script also picks newest by mtime.
- `explain-block` passes the *same* `--server-path` wrapper string to `lspmux client`.
  lspmux keys instances on `(workspace, env, server command)` — a mismatched string
  spawns a second server. For vtsls the wrapper is `~/.local/bin/zed-vtsls` on both sides
  (Zed `lsp.vtsls.binary` = lspmux `client --server-path ~/.local/bin/zed-vtsls`).

lspmux behaviour to know: when another client (Zed) already has a file open, lspmux
suppresses our `didOpen`; and rust-analyzer does not republish unchanged diagnostics,
while vtsls does not publish diagnostics for clean files at all. So in lspmux mode the
daemon sends a full-text `didChange` after `didOpen` and treats a non-empty `inlayHint`
answer or a hover answer as readiness; the `Diagnostics:` section is omitted when no
diagnostics notification was seen (rather than claiming "none"). Measured: shared Rust
call ~3.9 s total (3.3 s model), attach to Zed's instance, no new rust-analyzer process.

Go setup (already done on this machine): Zed `lsp.gopls.binary` = `~/go/bin/gopls` with
args `["-remote=auto"]`; explain-block runs the same `gopls -remote=auto`. The daemon
socket lives in `$TMPDIR` (`gopls-<hash>-daemon.<user>`), and Zed's GUI env and the task
shell share the same `TMPDIR`, so they find the same daemon. Measured: shared Go call
~4.3 s total (3.0 s model), one daemon, sessions listed by `gopls remote sessions`.

Progress: while waiting, the terminal shows a one-line spinner
(`⠋ reading types from the language server (3s)`, then `⠋ asking the model (2s)`), erased
before the result is printed. Only when stdout is a TTY; `NO_SPINNER=1` disables it.

### Resolution order (what gets explained)

1. **Selection present** (`ZED_SELECTED_TEXT` non-empty after strip) → explain the exact
   selection. If the selection can be located in the file, its enclosing item is sent as
   context only.
2. **No selection, cursor inside an item** → explain that whole item: function/method,
   struct, enum, trait, union, impl block, type alias, const, static, mod (Rust), or
   func, type, var, const (Go), or `def` / `async def` / `class` (Python; indentation
   defines the block, contiguous decorators `@...` and `#` comments above are included),
   or function / arrow const / class / method / interface / type / enum (JS/TS; brace
   matched, JSDoc and `//` comments above are included).
   Preceding doc comments and attributes are included.
3. **No selection, cursor not inside any item** (e.g. a `use`/`import` line, an attribute,
   a `mod` declaration) → explain the current line.
4. Line is blank/whitespace → `nothing to explain here`.

Guard: on the no-selection path, if `ZED_SYMBOL` (breadcrumb like `mod tests > fn foo`)
does not match the item at the row, the script prints `save the file and retry (...)` and
exits 1 — this catches a stale or unsaved buffer.

## Files

```
explain-block/explain-block            entry shim (the command; ~10 lines)
explain-block/explain_block/           the package (Python 3, stdlib only)
  cli.py                               main(), args/env, target resolution, prompt assembly
  model.py                             pi -p call, node/pi discovery
  render.py                            ANSI styling, word-wrap, spinner
  servers.py                           language-server discovery + shared-server commands
  lsp_client.py                        LspClient + readiness waits
  lsp_facts.py                         hover/inlay-hint/diagnostics fact sheet
  daemon.py                            warm LSP daemon (unix socket)
  languages/                           per-language support (rust.py, go.py, python.py, javascript.py, scanner.py, base.py)
explain-block/tests/                   python3 -m unittest discover -s tests -v
explain-block/prompt.md                system prompt / output contract
explain-block/glossary.json            {"rust": {"?": "…"}, "go": {"defer": "…"}}  (starts {})
explain-block/README.md                this file
```

The command name is hyphenated (`explain-block`, what PATH and `tasks.json` call) while
the Python package is `explain_block` (Python identifiers can't contain hyphens) — the shim
is the single place the two meet.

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

- Unsupported extensions print an unsupported-type error.
- The tokenisers are pragmatic: braces inside comments/strings are ignored by a small
  hand-written scanner (line comments, block comments, quoted strings, char literals,
  Go backtick strings, Rust raw strings; JS/TS template literals are treated as opaque and
  single-quoted strings as strings — regex literals are a known gap).
- JS/TS item extraction is a pragmatic subset: a `def`/function-like pattern inside a
  string or unusual syntax may fall back to the current-line explanation.
