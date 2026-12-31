"""Minimal JSON-RPC-over-stdio LSP client and the readiness-wait helpers."""
from __future__ import annotations

import json
import subprocess
import threading
import time

LSP_READY_TIMEOUT_S = 60


class LspClient:
    """Minimal JSON-RPC-over-stdio LSP client: initialize, hover, inlayHint, diagnostics."""

    def __init__(self, cmd, cwd, configuration=None):
        self._configuration = configuration
        self.proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._lock = threading.Lock()
        self._cond = threading.Condition()
        self._next_id = 0
        self._responses = {}
        self.notifications = []
        self.stderr_lines = []
        threading.Thread(target=self._read_loop, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stderr(self):
        try:
            for line in self.proc.stderr:
                self.stderr_lines.append(line.decode(errors="replace").rstrip())
                if len(self.stderr_lines) > 20:
                    del self.stderr_lines[:-20]
        except Exception:
            pass

    def stderr_tail(self) -> str:
        lines = [ln for ln in self.stderr_lines if ln.strip()]
        return lines[-1][:200] if lines else ""

    def _send(self, obj):
        data = json.dumps(obj).encode()
        with self._lock:
            try:
                self.proc.stdin.write(b"Content-Length: %d\r\n\r\n" % len(data) + data)
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                pass

    def _read_loop(self):
        f = self.proc.stdout
        while True:
            headers = {}
            while True:
                line = f.readline()
                if not line:
                    return
                line = line.decode(errors="replace")
                if line in ("\r\n", "\n"):
                    break
                k, _, v = line.partition(":")
                headers[k.strip().lower()] = v.strip()
            try:
                n = int(headers.get("content-length", "0"))
            except ValueError:
                return
            body = f.read(n)
            if not body:
                return
            try:
                msg = json.loads(body)
            except Exception:
                continue
            self._dispatch(msg)

    def _dispatch(self, msg):
        if msg.get("id") is not None and ("result" in msg or "error" in msg):
            with self._cond:
                self._responses[msg["id"]] = msg
                self._cond.notify_all()
        elif msg.get("id") is not None and "method" in msg:
            # Server -> client request: answer so the server never stalls.
            method = msg.get("method")
            if method == "workspace/configuration":
                items = ((msg.get("params") or {}).get("items")) or []
                if self._configuration is not None:
                    result = [self._configuration for _ in items]
                else:
                    result = [None] * len(items)
            elif method == "workspace/workspaceFolders":
                result = []
            else:
                result = None
            self._send({"jsonrpc": "2.0", "id": msg["id"], "result": result})
        else:
            self.notifications.append(msg)

    def request(self, method, params, timeout=20):
        with self._lock:
            self._next_id += 1
            rid = self._next_id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        deadline = time.monotonic() + timeout
        with self._cond:
            while rid not in self._responses:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(method)
                self._cond.wait(remaining)
            return self._responses.pop(rid)

    def notify(self, method, params):
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


class LspUnresponsive(Exception):
    """The language server stopped answering requests (silent/hung); recycle it."""


def _await_ready(
    client,
    uri,
    since_index=0,
    require_idle=True,
    timeout_s=LSP_READY_TIMEOUT_S,
    liveness_every=None,
    probe_timeout=4.0,
    probe_positions=None,
):
    """Wait for a publishDiagnostics notification for uri after `since_index` and, when
    require_idle, for all $/progress work to finish (rust-analyzer's cache priming returns
    partial hints: 0 -> 5 -> 0 -> 29). Returns (diagnostics | None, info).

    liveness_every: when set, after that many seconds without diagnostics send a cheap
    textDocument/documentSymbol request; if the server does not answer within probe_timeout
    it is silent/hung -> return early with info['unresponsive'] = True so the caller can
    recycle it instead of waiting for the full timeout.

    probe_positions: for servers that do not publish diagnostics for clean files (vtsls):
    hover one of these positions in a loop; a non-null answer marks semantic readiness
    (info['ready'] = True, diagnostics may be None)."""
    started = time.monotonic()
    deadline = started + timeout_s
    last_probe = started
    next_hover_probe = started
    next_symbol_probe = started
    diag = None
    active = set()
    probe_mode = probe_positions is not None
    probes = list(probe_positions or [])[:3]
    while time.monotonic() < deadline:
        diag = None
        for n in reversed(client.notifications[since_index:]):
            if n.get("method") == "textDocument/publishDiagnostics":
                params = n.get("params") or {}
                if params.get("uri") == uri:
                    diag = params.get("diagnostics") or []
                    break
        active = set()
        seen_progress = False
        for n in client.notifications[since_index:]:
            if n.get("method") == "$/progress":
                p = n.get("params") or {}
                tok = str(p.get("token"))
                kind = (p.get("value") or {}).get("kind")
                if kind == "begin":
                    active.add(tok)
                    seen_progress = True
                elif kind == "end":
                    active.discard(tok)
        if diag is not None and (not require_idle or not seen_progress or not active):
            if require_idle:
                time.sleep(0.25)  # let the final computation land
            return diag, {
                "waited": time.monotonic() - started,
                "active": [],
                "diagnostics_seen": True,
                "ready": True,
            }
        if probe_mode and not probes and time.monotonic() >= next_symbol_probe:
            # No hover-able token in the range (comment line, literal, single-char name):
            # accept a documentSymbol answer as readiness, like the shared-lspmux probe.
            try:
                res = client.request(
                    "textDocument/documentSymbol",
                    {"textDocument": {"uri": uri}},
                    timeout=5,
                )
            except TimeoutError:
                res = None
            if res is not None and res.get("result"):
                grace_deadline = time.monotonic() + 0.3
                while True:
                    for n in reversed(client.notifications[since_index:]):
                        if n.get("method") == "textDocument/publishDiagnostics":
                            p = n.get("params") or {}
                            if p.get("uri") == uri:
                                return p.get("diagnostics") or [], {
                                    "waited": time.monotonic() - started,
                                    "diagnostics_seen": True,
                                    "ready": True,
                                }
                    if time.monotonic() >= grace_deadline:
                        break
                    time.sleep(0.1)
                return None, {
                    "waited": time.monotonic() - started,
                    "diagnostics_seen": False,
                    "active": sorted(active),
                    "ready": True,
                }
            next_symbol_probe = time.monotonic() + 0.5
        if probes and time.monotonic() >= next_hover_probe:
            for pos in probes:
                try:
                    res = client.request(
                        "textDocument/hover",
                        {"textDocument": {"uri": uri}, "position": pos},
                        timeout=5,
                    )
                except TimeoutError:
                    continue
                if res.get("result") is not None:
                    # Give publishDiagnostics a short grace window: vtsls sends it just after
                    # the first semantic analysis, which is what the hover probe waited for.
                    grace_deadline = time.monotonic() + 1.2
                    while True:
                        for n in reversed(client.notifications[since_index:]):
                            if n.get("method") == "textDocument/publishDiagnostics":
                                p = n.get("params") or {}
                                if p.get("uri") == uri:
                                    return p.get("diagnostics") or [], {
                                        "waited": time.monotonic() - started,
                                        "diagnostics_seen": True,
                                        "ready": True,
                                    }
                        if time.monotonic() >= grace_deadline:
                            break
                        time.sleep(0.1)
                    return None, {
                        "waited": time.monotonic() - started,
                        "diagnostics_seen": False,
                        "active": sorted(active),
                        "ready": True,
                    }
            next_hover_probe = time.monotonic() + 0.5
        if liveness_every and (time.monotonic() - last_probe) >= liveness_every:
            try:
                client.request(
                    "textDocument/documentSymbol",
                    {"textDocument": {"uri": uri}},
                    timeout=probe_timeout,
                )
            except TimeoutError:
                return None, {
                    "unresponsive": True,
                    "waited": time.monotonic() - started,
                    "diagnostics_seen": diag is not None,
                    "active": sorted(active),
                }
            last_probe = time.monotonic()
        if client.proc.poll() is not None:
            return None, {
                "exited": True,
                "waited": time.monotonic() - started,
                "diagnostics_seen": diag is not None,
                "active": sorted(active),
            }
        time.sleep(0.1)
    return None, {
        "waited": time.monotonic() - started,
        "diagnostics_seen": diag is not None,
        "active": sorted(active),
    }


def _await_shared_ready(client, uri, since_index, range_, probe_positions=None, timeout_s=25.0):
    """Readiness for an lspmux-shared server. lspmux suppresses didOpen when another client
    (Zed) already has the file open and rust-analyzer does not re-publish unchanged
    diagnostics, so diagnostics may never arrive. Accept any sign that the server has
    answered for this document and is semantically ready:
      - a publishDiagnostics notification since `since_index`
      - a non-empty inlayHint answer for `range_`
      - a non-null hover answer for one of `probe_positions` (works even when the selected
        range produces no inlay hints at all)
      - a non-empty documentSymbol answer when no probe positions are available
    Returns (diagnostics | None, ready: bool); diagnostics is None when none was seen."""
    deadline = time.monotonic() + timeout_s
    probes = list(probe_positions or [])[:3]
    while time.monotonic() < deadline:
        for n in reversed(client.notifications[since_index:]):
            if n.get("method") == "textDocument/publishDiagnostics":
                p = n.get("params") or {}
                if p.get("uri") == uri:
                    return p.get("diagnostics") or [], True
        try:
            res = client.request(
                "textDocument/inlayHint",
                {"textDocument": {"uri": uri}, "range": range_},
                timeout=10,
            )
            if res.get("result"):
                return None, True
        except TimeoutError:
            pass
        if probes:
            for pos in probes:
                try:
                    res = client.request(
                        "textDocument/hover",
                        {"textDocument": {"uri": uri}, "position": pos},
                        timeout=10,
                    )
                except TimeoutError:
                    continue
                if res.get("result") is not None:
                    return None, True
        else:
            try:
                res = client.request(
                    "textDocument/documentSymbol",
                    {"textDocument": {"uri": uri}},
                    timeout=10,
                )
                if res.get("result"):
                    return None, True
            except TimeoutError:
                pass
        if client.proc.poll() is not None:
            return None, False
        time.sleep(0.35)
    return None, False


def _last_log_message(client) -> str:
    for n in reversed(client.notifications):
        if n.get("method") == "window/logMessage":
            msg = (n.get("params") or {}).get("message")
            if msg:
                return " ".join(str(msg).split())[:160]
    return ""


def _ready_failure_detail(client, info):
    parts = [f"waited {info.get('waited', 0):.1f}s"]
    if info.get("exited"):
        parts.append("server exited")
    if info.get("unresponsive"):
        parts.append("server unresponsive (no documentSymbol answer)")
    parts.append("diagnostics seen" if info.get("diagnostics_seen") else "no diagnostics")
    if info.get("active"):
        parts.append("active progress: " + ", ".join(info["active"][:3]))
    log = _last_log_message(client)
    if log:
        parts.append("last log: " + log)
    tail = client.stderr_tail()
    if tail:
        parts.append("stderr: " + tail)
    return "; ".join(parts)
