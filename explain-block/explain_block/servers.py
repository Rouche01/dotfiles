"""Language-server discovery and the shared-server (lspmux / gopls -remote) commands."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def find_rust_analyzer() -> str | None:
    """Zed downloads its own rust-analyzer binary; the rustup proxy on PATH has no component
    installed on this machine (`Unknown binary 'rust-analyzer'`), so prefer Zed's copy."""
    found = []
    for base in (
        Path.home() / "Library/Application Support/Zed/languages/rust-analyzer",
        Path.home() / ".local/share/zed/languages/rust-analyzer",
    ):
        if base.is_dir():
            for p in base.iterdir():
                if (
                    p.name.startswith("rust-analyzer-")
                    and not p.name.endswith(".metadata")
                    and p.is_file()
                    and os.access(p, os.X_OK)
                ):
                    found.append(p)
    if found:
        # Newest by mtime, name as tie-break: robust to Zed changing the naming scheme.
        return str(max(found, key=lambda p: (p.stat().st_mtime, p.name)))
    candidate = shutil.which("rust-analyzer")
    if candidate:
        try:
            res = subprocess.run([candidate, "--version"], capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                return candidate
        except Exception:
            pass
    return None


def _zed_dirs() -> list[Path]:
    return [
        Path.home() / "Library/Application Support/Zed",
        Path.home() / ".local/share/zed",
    ]


def find_zed_node() -> str | None:
    """Zed's bundled Node, the way Zed itself launches Node language servers. The task's
    login shell may resolve `node` to an old nvm default, so prefer Zed's copy."""
    cands = []
    for base in _zed_dirs():
        node_dir = base / "node"
        if node_dir.is_dir():
            for p in node_dir.glob("*/bin/node"):
                if p.is_file() and os.access(p, os.X_OK):
                    cands.append(p)
    if cands:
        return str(sorted(cands)[-1])
    return shutil.which("node")


def _python_lsp_command():
    """basedpyright as installed/downloaded by Zed, launched with Zed's bundled Node."""
    entry_rel = Path("languages/basedpyright/node_modules/basedpyright/langserver.index.js")
    for base in _zed_dirs():
        entry = base / entry_rel
        if entry.is_file():
            node = find_zed_node()
            if node:
                return [node, str(entry), "--stdio"]
    for name in ("basedpyright-langserver", "pyright-langserver"):
        p = shutil.which(name)
        if p:
            return [p, "--stdio"]
    return None


def _js_lsp_command(lang: str = "typescript"):
    """vtsls as downloaded by Zed, launched with Zed's bundled Node."""
    entry_rel = Path("languages/vtsls/node_modules/@vtsls/language-server/bin/vtsls.js")
    for base in _zed_dirs():
        entry = base / entry_rel
        if entry.is_file():
            node = find_zed_node()
            if node:
                return [node, str(entry), "--stdio"]
    for name in ("typescript-language-server", "vtsls"):
        p = shutil.which(name)
        if p:
            return [p, "--stdio"]
    return None


def find_lspmux() -> str | None:
    p = shutil.which("lspmux")
    if p:
        return p
    for cand in (Path.home() / ".cargo/bin/lspmux", Path.home() / ".local/bin/lspmux"):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


def shared_ls_enabled() -> bool:
    """EXPLAIN_BLOCK_USE_LSPMUX=1 turns on sharing the language server with Zed where
    possible: lspmux for Rust and JavaScript/TypeScript, and gopls' own daemon for Go
    (`gopls -remote=auto`). Without it, the tool spawns a private language server."""
    return os.environ.get("EXPLAIN_BLOCK_USE_LSPMUX", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def use_lspmux() -> bool:
    """lspmux is enabled via the env switch, installed, and its server is reachable."""
    if not shared_ls_enabled():
        return False
    exe = find_lspmux()
    if not exe:
        return False
    try:
        res = subprocess.run([exe, "status"], capture_output=True, text=True, timeout=3)
        return res.returncode == 0
    except Exception:
        return False


# Wrapper scripts (dotfiles/bin, symlinked into ~/.local/bin) that Zed's lsp config and
# this tool both pass as lspmux --server-path. lspmux keys shared instances on
# (workspace, environment, server command), so the string must match exactly.
LSPMUX_WRAPPERS = {
    "rust": ".local/bin/zed-rust-analyzer",
    "typescript": ".local/bin/zed-vtsls",
    "typescriptreact": ".local/bin/zed-vtsls",
    "javascript": ".local/bin/zed-vtsls",
    "javascriptreact": ".local/bin/zed-vtsls",
}


def lspmux_wrapper(lang: str) -> str | None:
    rel = LSPMUX_WRAPPERS.get(lang)
    if not rel:
        return None
    p = Path.home() / rel
    return str(p) if p.is_file() and os.access(p, os.X_OK) else None


def uses_lspmux(lang: str) -> bool:
    """True when `lang` should go through lspmux with the same --server-path string Zed's
    lsp config uses (wrapper exists and the lspmux server is reachable)."""
    return lspmux_wrapper(lang) is not None and use_lspmux()


_gopls_remote_ok = None


def gopls_supports_remote() -> bool:
    """gopls has the -remote daemon flag (checked once via `gopls help`)."""
    global _gopls_remote_ok
    if _gopls_remote_ok is None:
        try:
            res = subprocess.run(["gopls", "help"], capture_output=True, text=True, timeout=10)
            _gopls_remote_ok = "-remote" in (res.stdout + res.stderr)
        except Exception:
            _gopls_remote_ok = False
    return _gopls_remote_ok


_lsp_cmd_cache = {}


def lsp_command(lang: str):
    """Argv list for the language server process, or None (cached per process)."""
    if lang not in _lsp_cmd_cache:
        _lsp_cmd_cache[lang] = _lsp_command(lang)
    return _lsp_cmd_cache[lang]


def _lsp_command(lang: str):
    if lang == "rust":
        ra = find_rust_analyzer()
        if not ra:
            return None
        if uses_lspmux("rust"):
            return [find_lspmux(), "client", "--server-path", lspmux_wrapper("rust")]
        return [ra]
    if lang == "go":
        gopls = shutil.which("gopls")
        if not gopls:
            for cand in (
                Path.home() / "go/bin/gopls",
                Path("/opt/homebrew/bin/gopls"),
                Path("/usr/local/bin/gopls"),
            ):
                if cand.is_file() and os.access(cand, os.X_OK):
                    gopls = str(cand)
                    break
        if not gopls:
            return None
        if shared_ls_enabled() and gopls_supports_remote():
            # gopls has its own daemon mode: `-remote=auto` connects to a shared gopls
            # server (starting it if needed). Each client gets its own session, so
            # documents and diagnostics behave normally (no lspmux-style suppression).
            return [gopls, "-remote=auto"]
        return [gopls]
    if lang == "python":
        # basedpyright is not lspmux-compatible: it emits window/logMessage before the
        # initialize response, which lspmux's server handshake rejects. Always direct.
        return _python_lsp_command()
    if lang in ("javascript", "javascriptreact", "typescript", "typescriptreact"):
        if uses_lspmux(lang):
            return [find_lspmux(), "client", "--server-path", lspmux_wrapper(lang)]
        return _js_lsp_command(lang)
    return None
