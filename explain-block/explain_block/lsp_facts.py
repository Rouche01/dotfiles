"""The language-server fact sheet: hover/inlay-hint/diagnostics collection for a range."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import languages
from .languages.scanner import JS_LANGS
from .lsp_client import (
    LSP_READY_TIMEOUT_S,
    LspClient,
    LspUnresponsive,
    _await_ready,
    _await_shared_ready,
    _ready_failure_detail,
)
from .servers import lsp_command, use_lspmux

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _hover_text(result) -> str:
    if not result:
        return ""
    contents = result.get("contents")
    if isinstance(contents, dict):
        md = contents.get("value") or ""
    elif isinstance(contents, list):
        parts = []
        for c in contents:
            if isinstance(c, str):
                parts.append(c)
            elif isinstance(c, dict):
                parts.append(c.get("value") or "")
        md = "\n".join(parts)
    elif isinstance(contents, str):
        md = contents
    else:
        return ""
    lines = [ln.strip() for ln in md.splitlines()]
    lines = [ln for ln in lines if ln and not ln.startswith("```") and ln != "---"]
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def _hint_label(label) -> str:
    if isinstance(label, str):
        return label
    if isinstance(label, list):
        out = []
        for part in label:
            if isinstance(part, dict):
                out.append(str(part.get("value", "")))
            else:
                out.append(str(part))
        return "".join(out)
    return str(label or "")


def _hint_name(lines, line_idx, col) -> str:
    if line_idx >= len(lines):
        return ""
    prefix = lines[line_idx][:col]
    m = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*$", prefix)
    if m:
        return m.group(1)
    return ""


def _hover_candidates(lines, start0, end0, lang, limit=16):
    """Pick up to `limit` distinctive identifiers in the range: calls/methods first,
    then types, then the rest. Returns [(token, line_idx, col)]."""
    keywords = languages.get(lang).KEYWORDS
    is_js = lang in JS_LANGS
    seen = {}
    for idx in range(max(0, start0), min(len(lines) - 1, end0) + 1):
        code = lines[idx]
        if is_js:
            if code.lstrip().startswith(("/*", "*", "*/")):
                continue  # JSDoc / block-comment line
            cut = code.find("//")
            if cut != -1:
                code = code[:cut]
            block = code.find("/*")
            if block != -1:
                code = code[:block]
        else:
            cut = code.find("#") if lang == "python" else code.find("//")
            if cut != -1:
                code = code[:cut]
        if not code.strip():
            continue
        for m in IDENT_RE.finditer(code):
            tok = m.group(0)
            if tok in keywords or len(tok) < 2 or tok in seen:
                continue
            after = code[m.end() :].lstrip()
            before = code[: m.start()].rstrip()
            if after.startswith("(") or before.endswith("."):
                prio = 0
            elif tok[0].isupper():
                prio = 1
            else:
                prio = 2
            seen[tok] = (prio, len(seen), idx, m.start())
    ordered = sorted(seen.items(), key=lambda kv: (kv[1][0], kv[1][1]))
    return [(tok, v[2], v[3]) for tok, v in ordered[:limit]]


def _initialize_lsp(client, workdir, lang: str = "rust"):
    # Per-language capabilities/options come from the language module. For Rust this disables
    # flycheck (`checkOnSave: false`, `check.command: off`): cargo check is slow and contends
    # with Zed's own rust-analyzer for the cargo lock.
    init_options = getattr(languages.get(lang), "INIT_OPTIONS", {})
    client.request(
        "initialize",
        {
            "processId": os.getpid(),
            "rootUri": "file://" + workdir,
            "initializationOptions": init_options,
            "capabilities": {
                "window": {"workDoneProgress": True},
                "textDocument": {
                    "documentSymbol": {"hierarchicalDocumentSymbolSupport": True},
                    "hover": {"contentFormat": ["markdown", "plaintext"]},
                    "inlayHint": {},
                    "publishDiagnostics": {},
                },
                "workspace": {"configuration": True, "workspaceFolders": True},
            },
            "workspaceFolders": [{"uri": "file://" + workdir, "name": Path(workdir).name}],
        },
        timeout=20,
    )
    client.notify("initialized", {})


def _collect_facts(client, uri, lines, start_line, end_line, lang, diagnostics):
    start0 = start_line - 1
    end0 = end_line - 1
    range_ = {
        "start": {"line": max(0, start0), "character": 0},
        "end": {"line": min(end0 + 1, len(lines) - 1), "character": 0},
    }

    raw_hints = []
    request_timeouts = 0
    if getattr(languages.get(lang), "INLAY_HINTS", False):
        # rust-analyzer can return empty/partial hints right after priming, so retry briefly
        # for Rust only. Other servers (basedpyright) answer synchronously — an empty result
        # is a real "no hints in this range" and retrying would just waste 3 s.
        retry = lang == "rust"
        retry_until = time.monotonic() + (3.0 if retry else 0.0)
        while True:
            try:
                res = client.request(
                    "textDocument/inlayHint",
                    {"textDocument": {"uri": uri}, "range": range_},
                    timeout=10,
                )
                raw_hints = res.get("result") or []
            except TimeoutError:
                raw_hints = []
                request_timeouts += 1
                if request_timeouts >= 2:
                    raise LspUnresponsive("inlayHint")
            if raw_hints or not retry or time.monotonic() >= retry_until:
                break
            time.sleep(0.3)

    hints_out = []
    for h in raw_hints:
        lbl = _hint_label(h.get("label")).strip()
        if not lbl:
            continue
        pos = h.get("position") or {}
        li = pos.get("line", 0)
        col = pos.get("character", 0)
        name = _hint_name(lines, li, col)
        if lbl.startswith(":"):
            typ = lbl.lstrip(": ").strip()
            if typ:
                hints_out.append(f"{name}: {typ}" if name else typ)
        elif lbl.endswith(":"):
            continue  # parameter-name hint
        elif name:
            hints_out.append(f"{name}: {lbl}")
        elif " " not in lbl:
            hints_out.append(lbl)
        # a nameless label with spaces (e.g. "fn main") is not a useful type hint
    hints_out = list(dict.fromkeys(hints_out))[:30]

    hovers_out = []
    for tok, li, col in _hover_candidates(lines, start0, end0, lang):
        try:
            res = client.request(
                "textDocument/hover",
                {"textDocument": {"uri": uri}, "position": {"line": li, "character": col}},
                timeout=10,
            )
        except TimeoutError:
            request_timeouts += 1
            if request_timeouts >= 2:
                raise LspUnresponsive("hover")
            continue
        txt = _hover_text(res.get("result"))
        if txt:
            hovers_out.append(f"{tok} (line {li + 1}): {txt[:280]}")

    diag_out = []
    for d in diagnostics or []:
        rng = d.get("range") or {}
        dline = ((rng.get("start") or {}).get("line", -1)) + 1
        if dline < start_line or dline > end_line:
            continue
        sev = {1: "error", 2: "warning", 3: "info", 4: "hint"}.get(
            d.get("severity"), "diagnostic"
        )
        msg = " ".join(str(d.get("message", "")).split())[:240]
        diag_out.append(f"{sev} at line {dline}: {msg}")

    sections = []
    if hints_out:
        sections.append("Inferred types (inlay hints):")
        sections.extend(f"  {x}" for x in hints_out)
    if hovers_out:
        sections.append("Symbols (hover):")
        sections.extend(f"  {x}" for x in hovers_out[:16])
    if diag_out:
        sections.append("Diagnostics:")
        sections.extend(f"  {x}" for x in diag_out)
    elif diagnostics is not None:
        sections.append("Diagnostics: none")
    # diagnostics is None → shared server did not republish them; omit the section
    return "\n".join(sections)


def build_fact_sheet(lang, file_path, workdir, text, lines, start_line, end_line):
    """One-shot path: spawn a fresh language server, wait for readiness, collect facts.
    Returns (status, text): 'ok' with facts (possibly empty) or 'unavailable' with reason."""
    cmd = lsp_command(lang)
    if not cmd:
        return "unavailable", f"no language server found for {lang}"
    uri = "file://" + str(file_path)
    try:
        client = LspClient(
            cmd, workdir, configuration=getattr(languages.get(lang), "LSP_CONFIGURATION", None)
        )
    except OSError as exc:
        return "unavailable", f"cannot start language server: {exc}"
    try:
        _initialize_lsp(client, workdir, lang)
        client.notify(
            "textDocument/didOpen",
            {"textDocument": {"uri": uri, "languageId": lang, "version": 1, "text": text}},
        )
        if lang == "rust" and use_lspmux():
            client.notify(
                "textDocument/didChange",
                {
                    "textDocument": {"uri": uri, "version": 2},
                    "contentChanges": [{"text": text}],
                },
            )
            start0 = max(0, start_line - 1)
            end0 = min(end_line - 1, len(lines) - 1)
            rng = {
                "start": {"line": start0, "character": 0},
                "end": {"line": min(end0 + 1, len(lines) - 1), "character": 0},
            }
            probe_positions = [
                {"line": li, "character": col}
                for _tok, li, col in _hover_candidates(lines, start0, end0, lang)
            ]
            diags, ready = _await_shared_ready(
                client, uri, 0, rng, probe_positions=probe_positions
            )
            if not ready:
                return "unavailable", "shared rust-analyzer did not answer (lspmux)"
            return "ok", _collect_facts(client, uri, lines, start_line, end_line, lang, diags)
        liveness = 3.0 if getattr(languages.get(lang), "LIVENESS_PROBE", False) else None
        probe_positions = None
        if getattr(languages.get(lang), "PROBE_READINESS", False):
            start0 = max(0, start_line - 1)
            end0 = min(end_line - 1, len(lines) - 1)
            probe_positions = [
                {"line": li, "character": col}
                for _tok, li, col in _hover_candidates(lines, start0, end0, lang)
            ]
        diagnostics, info = _await_ready(
            client,
            uri,
            timeout_s=LSP_READY_TIMEOUT_S,
            liveness_every=liveness,
            probe_positions=probe_positions,
        )
        if not info.get("ready"):
            return (
                "unavailable",
                f"language server did not become ready ({_ready_failure_detail(client, info)})",
            )
        return "ok", _collect_facts(client, uri, lines, start_line, end_line, lang, diagnostics)
    except LspUnresponsive as exc:
        return "unavailable", f"language server stopped responding ({exc})"
    except TimeoutError as exc:
        return "unavailable", f"language server timed out ({exc})"
    finally:
        client.close()
