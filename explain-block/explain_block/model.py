"""Model call via `pi -p` and the Node/Pi binary discovery."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompt.md"

TIMEOUT_S = 90
MODEL_PROVIDER = "openrouter"
MODEL_ID = "deepseek/deepseek-v4.1-flash-1214"

# pi 1.11.0 needs Node >= 22 (it imports `enableCompileCache` from node:module). Zed tasks
# run in a login shell where nvm may resolve `node` to an older version (v20 on this
# machine), so the script picks a suitable node for the pi subprocess itself.
MIN_NODE = (22, 0, 0)


def _node_version(node_path: str):
    try:
        out = subprocess.run(
            [node_path, "--version"], capture_output=True, text=True, timeout=5
        ).stdout
    except Exception:
        return None
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", out.strip())
    return tuple(int(x) for x in m.groups()) if m else None


def find_node() -> str | None:
    """Highest Node >= MIN_NODE we can find on this machine, or None."""
    candidates = {}
    nvm_root = Path(os.environ.get("NVM_DIR", str(Path.home() / ".nvm"))) / "versions" / "node"
    if nvm_root.is_dir():
        for d in nvm_root.iterdir():
            m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", d.name)
            node = d / "bin" / "node"
            if m and node.is_file() and os.access(node, os.X_OK):
                candidates[tuple(int(x) for x in m.groups())] = str(node)
    for p in (
        Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
        / "pi-node"
        / "current"
        / "bin"
        / "node",
        Path("/opt/homebrew/bin/node"),
        Path("/usr/local/bin/node"),
        Path(shutil.which("node") or "/nonexistent"),
    ):
        if p.is_file() and os.access(p, os.X_OK):
            v = _node_version(str(p))
            if v:
                candidates.setdefault(v, str(p))
    ok = [(v, p) for v, p in candidates.items() if v >= MIN_NODE]
    return max(ok)[1] if ok else None


def resolve_pi() -> str | None:
    for p in (
        shutil.which("pi"),
        str(Path.home() / ".local/bin/pi"),
        str(Path.home() / ".pi/agent/bin/pi"),
    ):
        if p and os.access(p, os.X_OK):
            return p
    return None


def run_model(user_message: str, workdir: str):
    pi_exe = resolve_pi()
    if pi_exe is None:
        print("pi is not on PATH")
        return None, 0.0
    env = os.environ.copy()
    node = find_node()
    if node:
        env["PATH"] = str(Path(node).parent) + os.pathsep + env.get("PATH", "")
    argv = [
        pi_exe,
        "-p",
        "--no-session",
        "--no-builtin-tools",
        "--no-context-files",
        "--provider",
        MODEL_PROVIDER,
        "--model",
        MODEL_ID,
        "--append-system-prompt",
        str(PROMPT_PATH),
        "--",
        user_message,
    ]
    started = time.monotonic()
    try:
        res = subprocess.run(
            argv,
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            env=env,
        )
    except subprocess.TimeoutExpired:
        print(f"timed out after {TIMEOUT_S}s")
        return None, time.monotonic() - started
    except FileNotFoundError:
        print("pi is not on PATH")
        return None, time.monotonic() - started
    if res.returncode != 0:
        err = (res.stderr or "").strip()
        lines = [ln for ln in err.splitlines() if ln.strip()] if err else []
        errors = [ln for ln in lines if "Error" in ln]
        msg = errors[0] if errors else (lines[0] if lines else f"pi exited with {res.returncode}")
        print(f"pi failed: {msg.strip()[:500]}")
        return None, time.monotonic() - started
    out = (res.stdout or "").strip()
    if not out:
        print("no answer")
        return None, time.monotonic() - started
    return out, time.monotonic() - started
