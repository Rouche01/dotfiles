"""Terminal rendering for the model gist: ANSI styling, word-wrap, spinner."""
from __future__ import annotations

import os
import re
import shutil
import sys
import threading
import time

RESET = "\x1b[0m"
STYLES = {
    "code": "\x1b[36m",
    "bold": "\x1b[1m",
    "guess": "\x1b[33m",
    "head": "\x1b[1;36m",
    "dim": "\x1b[2m",
}

INLINE_RE = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*)")
HEADING_RE = re.compile(r"^(not obvious|types)\s*:(.*)$", re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*[-*•–]\s+(.*)$")
GUESS_RE = re.compile(r"^guess[:：]?$", re.IGNORECASE)


def _use_color() -> bool:
    return not os.environ.get("NO_COLOR")


def _style(name: str) -> str:
    return STYLES.get(name, "") if _use_color() else ""


def _term_width(default: int = 100) -> int:
    try:
        cols = shutil.get_terminal_size((default, 24)).columns
    except Exception:
        cols = default
    if not cols or cols < 20:
        cols = default
    return cols - 1


def parse_inline(text: str):
    spans = []
    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            spans.append((text[pos : m.start()], ""))
        tok = m.group(0)
        if tok.startswith("`"):
            spans.append((tok[1:-1], "code"))
        else:
            spans.append((tok[2:-2], "bold"))
        pos = m.end()
    if pos < len(text):
        spans.append((text[pos:], ""))
    return spans


def inline_tokens(text: str):
    """Split into (word, style, space_before). Adjacent spans with no whitespace between
    them (e.g. ``code``;) stay attached instead of gaining a space."""
    tokens = []
    buf = []
    cur_style = ""
    space_before = True

    def flush():
        nonlocal buf, space_before
        if buf:
            tokens.append(("".join(buf), cur_style, space_before))
            buf = []
            space_before = False

    for chunk, chunk_style in parse_inline(text):
        if chunk_style != cur_style:
            flush()
            cur_style = chunk_style
        for ch in chunk:
            if ch.isspace():
                flush()
                space_before = True
            else:
                buf.append(ch)
    flush()
    return tokens


def wrap_words(words, width: int, first_indent: str = "", next_indent: str = ""):
    if not words:
        return []
    lines = []
    cur = []
    cur_len = 0
    indent = first_indent
    room = max(10, width - len(indent))
    for tok in words:
        w, st, spb = tok
        add = len(w) + (1 if cur and spb else 0)
        if cur and cur_len + add > room:
            lines.append((indent, cur))
            indent = next_indent
            room = max(10, width - len(indent))
            cur = [tok]
            cur_len = len(w)
        else:
            cur.append(tok)
            cur_len += add
    if cur:
        lines.append((indent, cur))
    out = []
    for ind, ws in lines:
        parts = [ind]
        for i, (w, st, spb) in enumerate(ws):
            if i and spb:
                parts.append(" ")
            code = _style(st) if st else ""
            parts.append(code + w + (RESET if code else ""))
        out.append("".join(parts))
    return out


def parse_blocks(text: str):
    blocks = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        m = HEADING_RE.match(s)
        if m:
            blocks.append(["head", m.group(1).capitalize(), m.group(2).strip()])
            continue
        m = BULLET_RE.match(raw)
        if m:
            blocks.append(["bullet", m.group(1).strip()])
            continue
        if blocks and blocks[-1][0] == "bullet":
            blocks[-1][1] += " " + s
        elif blocks and blocks[-1][0] == "para":
            blocks[-1][1] += " " + s
        elif blocks and blocks[-1][0] == "head" and blocks[-1][2]:
            blocks[-1][2] += " " + s
        else:
            blocks.append(["para", s])
    return blocks


def render_gist(text: str, width: int | None = None) -> str:
    if width is None:
        width = _term_width()
    blocks = parse_blocks(text)
    if not blocks:
        return text.strip()
    lines = []
    for b in blocks:
        kind = b[0]
        if kind == "head":
            if lines:
                lines.append("")
            head_str = _style("head") + b[1] + ":" + (RESET if _use_color() else "")
            rest = b[2].strip()
            if rest:
                wrapped = wrap_words(inline_tokens(rest), width, "", "  ")
                if wrapped:
                    lines.append(head_str + " " + wrapped[0].lstrip())
                    lines.extend(wrapped[1:])
                else:
                    lines.append(head_str)
            else:
                lines.append(head_str)
        elif kind == "bullet":
            ws = inline_tokens(b[1])
            if ws and GUESS_RE.match(ws[0][0]):
                ws[0] = (ws[0][0], "guess", ws[0][2])
            wrapped = wrap_words(ws, width, "    ", "    ")
            if wrapped:
                mark = _style("code") + "•" + (RESET if _use_color() else "") + " "
                lines.append("  " + mark + wrapped[0][4:])
                lines.extend(wrapped[1:])
        else:
            lines.extend(wrap_words(inline_tokens(b[1]), width, "", ""))
    return "\n".join(lines)


def render_header(name: str, shown: str, start_line: int, end_line: int, elapsed: float) -> str:
    meta = f" — {shown}:{start_line}-{end_line} ({elapsed:.1f}s)"
    if _use_color():
        return f"{STYLES['head']}{name}{RESET}{STYLES['dim']}{meta}{RESET}"
    return name + meta


class Spinner:
    """One-line progress indicator on stdout while waiting (tty only; off when piped or
    NO_SPINNER is set). Erases its line before real output is printed."""

    def __init__(self):
        self.enabled = sys.stdout.isatty() and not os.environ.get("NO_SPINNER")
        self.label = ""
        self.started = time.monotonic()
        self._stop = threading.Event()
        self._thread = None

    def set(self, label: str):
        self.label = label
        if self.enabled and self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def _run(self):
        frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        i = 0
        while not self._stop.wait(0.12):
            elapsed = int(time.monotonic() - self.started)
            sys.stdout.write(f"\r\x1b[K{frames[i % len(frames)]} {self.label} ({elapsed}s)")
            sys.stdout.flush()
            i += 1

    def stop(self):
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=1)
            self._thread = None
            sys.stdout.write("\r\x1b[K")
            sys.stdout.flush()
