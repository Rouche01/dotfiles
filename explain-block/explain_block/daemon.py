"""Warm language-server daemon: one long-lived LSP session + fact-sheet cache per
(language, workdir, server command), reached over a unix socket."""
from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import languages
from .lsp_client import (
    LspClient,
    LspUnresponsive,
    _await_ready,
    _await_shared_ready,
    _ready_failure_detail,
)
from .lsp_facts import _collect_facts, _hover_candidates, _initialize_lsp, build_fact_sheet
from .servers import lsp_command, uses_lspmux

# -- warm daemon: keeps the language server alive across invocations -------------


DAEMON_IDLE_S = 1800


def _daemon_socket(lang, workdir):
    # Include the full language-server command in the key: direct vs lspmux vs
    # `gopls -remote=auto` must not collide (switching EXPLAIN_BLOCK_USE_LSPMUX changes
    # the command and therefore the socket).
    cmd = lsp_command(lang) or []
    key = hashlib.sha1((lang + "|" + workdir + "|" + "|".join(cmd)).encode()).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"explain-block-{os.getuid()}" / f"{lang}-{key}.sock"


def _socket_connect(sp, timeout_s=0.5):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout_s)
    try:
        s.connect(str(sp))
        return s
    except OSError:
        try:
            s.close()
        except Exception:
            pass
        return None


def _spawn_daemon(lang, workdir):
    try:
        subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve().parent.parent / "explain-block"),
                "--lsp-daemon",
                lang,
                workdir,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
    except Exception:
        pass


def get_fact_sheet(lang, file_path, workdir, text, lines, start_line, end_line):
    """Ask the warm daemon (starting it if needed). Falls back to a one-shot language
    server only when the daemon cannot be reached at all."""
    sp = _daemon_socket(lang, workdir)
    sock = _socket_connect(sp)
    if sock is None:
        _spawn_daemon(lang, workdir)
        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline and sock is None:
            time.sleep(0.12)
            sock = _socket_connect(sp)
    if sock is None:
        return build_fact_sheet(lang, file_path, workdir, text, lines, start_line, end_line)
    try:
        sock.settimeout(120)
        payload = {
            "file": str(file_path),
            "text": text,
            "start": start_line,
            "end": end_line,
        }
        sock.sendall((json.dumps(payload) + "\n").encode())
        data = b""
        while b"\n" not in data:
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
        line = data.split(b"\n", 1)[0]
        if not line:
            return build_fact_sheet(lang, file_path, workdir, text, lines, start_line, end_line)
        resp = json.loads(line.decode())
        return resp.get("status", "unavailable"), resp.get("text") or resp.get("reason") or ""
    except Exception:
        return build_fact_sheet(lang, file_path, workdir, text, lines, start_line, end_line)
    finally:
        try:
            sock.close()
        except Exception:
            pass


def _daemon_handle(client, opened, lang, req):
    file_str = req["file"]
    uri = "file://" + file_str
    text = req["text"]
    h = hashlib.sha1(text.encode()).hexdigest()
    entry = opened.get(uri)
    if entry is not None and entry[0] != h:
        client.notify("textDocument/didClose", {"textDocument": {"uri": uri}})
        entry = None
    lines = text.split("\n")
    # lspmux-shared servers (Rust, JS/TS): lspmux suppresses our didOpen when another
    # client (Zed) has the file open and diagnostics may not be republished; a full-text
    # didChange after didOpen forces re-analysis. Go (gopls sessions) and Python (direct)
    # handle this normally.
    shared = uses_lspmux(lang)
    if entry is None:
        mark = len(client.notifications)
        client.notify(
            "textDocument/didOpen",
            {"textDocument": {"uri": uri, "languageId": lang, "version": 1, "text": text}},
        )
        if shared:
            # lspmux suppresses didOpen when another client (Zed) already has this file
            # open; didChange is forwarded verbatim (same text: Zed saved before the task).
            client.notify(
                "textDocument/didChange",
                {
                    "textDocument": {"uri": uri, "version": 2},
                    "contentChanges": [{"text": text}],
                },
            )
        # Mark the doc open immediately: a retry after a timeout must not send a second
        # didOpen (rust-analyzer logs "duplicate DidOpenTextDocument" and then never
        # publishes diagnostics for it).
        opened[uri] = (h, mark, None)
        diags = None
    else:
        _, mark, diags = entry
    if diags == "unknown":
        pass  # resolved earlier: shared server does not republish diagnostics
    elif diags is None:
        if shared:
            start0 = max(0, req["start"] - 1)
            end0 = min(req["end"] - 1, len(lines) - 1)
            # end0 + 1 can point past the end of the file when the selection reaches the
            # last line (a selection that includes the trailing newline counts one more
            # line); clamp like _collect_facts does or the server rejects the range with
            # "Invalid offset LineCol".
            rng = {
                "start": {"line": start0, "character": 0},
                "end": {"line": min(end0 + 1, len(lines) - 1), "character": 0},
            }
            probe_positions = [
                {"line": li, "character": col}
                for _tok, li, col in _hover_candidates(lines, start0, end0, lang)
            ]
            got_diags, ready = _await_shared_ready(
                client, uri, mark, rng, probe_positions=probe_positions
            )
            if not ready:
                return {
                    "status": "unavailable",
                    "reason": "daemon: shared language server did not answer (lspmux)",
                }
            diags = got_diags if got_diags is not None else "unknown"
            opened[uri] = (h, mark, diags)
        else:
            liveness = 3.0 if getattr(languages.get(lang), "LIVENESS_PROBE", False) else None
            probe_positions = None
            if getattr(languages.get(lang), "PROBE_READINESS", False):
                start0 = max(0, req["start"] - 1)
                end0 = min(req["end"] - 1, len(lines) - 1)
                probe_positions = [
                    {"line": li, "character": col}
                    for _tok, li, col in _hover_candidates(lines, start0, end0, lang)
                ]
            diags, info = _await_ready(
                client,
                uri,
                since_index=mark,
                require_idle=False,
                timeout_s=30,
                liveness_every=liveness,
                probe_positions=probe_positions,
            )
            if not info.get("ready"):
                return {
                    "status": "unavailable",
                    "reason": f"daemon: no diagnostics after didOpen ({_ready_failure_detail(client, info)})",
                }
            opened[uri] = (h, mark, diags if diags is not None else "unknown")
    if not shared:
        # Cheap liveness ping. The cached-diagnostics path below skips _await_ready, so a
        # server that went silent after an earlier request would otherwise make every
        # hover wait its full 10 s timeout. documentSymbol answers in ~0 ms when alive.
        try:
            client.request(
                "textDocument/documentSymbol",
                {"textDocument": {"uri": uri}},
                timeout=2.0,
            )
        except TimeoutError:
            return {
                "status": "unavailable",
                "reason": "daemon: language server unresponsive (no documentSymbol answer)",
            }
    try:
        facts = _collect_facts(
            client, uri, lines, req["start"], req["end"], lang, None if diags == "unknown" else diags
        )
    except LspUnresponsive as exc:
        return {
            "status": "unavailable",
            "reason": f"daemon: language server stopped responding ({exc})",
        }
    return {"status": "ok", "text": facts}


def _start_client(lang, workdir):
    """Spawn and initialize a language-server client; None on failure."""
    cmd = lsp_command(lang)
    if not cmd:
        return None
    client = None
    try:
        client = LspClient(
            cmd, workdir, configuration=getattr(languages.get(lang), "LSP_CONFIGURATION", None)
        )
        _initialize_lsp(client, workdir, lang)
        return client
    except Exception:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
        return None


def _daemon_main(lang, workdir):
    cmd = lsp_command(lang)
    if not cmd:
        return 1
    sp = _daemon_socket(lang, workdir)
    try:
        sp.parent.mkdir(parents=True, exist_ok=True)
        if sp.exists():
            sp.unlink()
    except OSError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        srv.bind(str(sp))
        srv.listen(4)
    except OSError:
        return 1
    srv.settimeout(60)
    client = _start_client(lang, workdir)
    if client is None:
        try:
            srv.close()
        except Exception:
            pass
        return 1
    opened = {}
    idle = 0
    try:
        while idle < (DAEMON_IDLE_S // 60):
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                idle += 1
                continue
            idle = 0
            try:
                conn.settimeout(180)
                data = b""
                while b"\n" not in data:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                line = data.split(b"\n", 1)[0]
                if not line:
                    conn.close()
                    continue
                req = json.loads(line.decode())
                # A long-lived language server can go silent for new documents (observed:
                # basedpyright stopped publishing diagnostics after earlier requests). If a
                # request comes back unavailable, recycle the server and retry once so the
                # daemon recovers instead of failing every later request.
                if client.proc.poll() is not None:
                    fresh = _start_client(lang, workdir)
                    if fresh is not None:
                        client = fresh
                        opened.clear()
                resp = _daemon_handle(client, opened, lang, req)
                if resp.get("status") == "unavailable":
                    try:
                        client.close()
                    except Exception:
                        pass
                    opened.clear()
                    fresh = _start_client(lang, workdir)
                    if fresh is not None:
                        client = fresh
                        resp = _daemon_handle(client, opened, lang, req)
                conn.sendall((json.dumps(resp) + "\n").encode())
            except Exception as exc:
                try:
                    conn.sendall(
                        (
                            json.dumps(
                                {"status": "unavailable", "reason": f"daemon error: {exc}"}
                            )
                            + "\n"
                        ).encode()
                    )
                except Exception:
                    pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
    finally:
        try:
            client.close()
        except Exception:
            pass
        try:
            srv.close()
        except Exception:
            pass
        try:
            sp.unlink()
        except OSError:
            pass
    return 0
