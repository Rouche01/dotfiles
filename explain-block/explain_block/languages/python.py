"""Python language support: indentation-based item extraction and imports."""
from __future__ import annotations

import re

from .base import Item

KEYWORDS = frozenset(
    "and as assert async await break class continue def del elif else except finally for from "
    "global if import in is lambda nonlocal not or pass raise return try while with yield "
    "True False None match case".split()
)
ROOT_MARKERS = (
    "pyproject.toml",
    "pyrightconfig.json",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
)
INLAY_HINTS = True
INIT_OPTIONS = {}
LIVENESS_PROBE = True

_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)")
_CLASS_RE = re.compile(r"^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)")


def _indent(line: str) -> int:
    expanded = line.expandtabs(8)
    return len(expanded) - len(expanded.lstrip())


def _item_at(line: str):
    m = _DEF_RE.match(line)
    if m:
        return "def", m.group(1)
    m = _CLASS_RE.match(line)
    if m:
        return "class", m.group(1)
    return None


def _item_end(lines, i: int) -> int:
    """Indentation-based block end: last following line indented deeper than `lines[i]`
    (blank lines don't end the block; the first non-blank line at indent <= base does)."""
    base_indent = _indent(lines[i])
    end = i
    j = i + 1
    n = len(lines)
    while j < n:
        raw = lines[j]
        if not raw.strip():
            j += 1
            continue
        if _indent(raw) <= base_indent:
            break
        end = j
        j += 1
    return end


def _item_start(lines, i: int) -> int:
    """Walk up over contiguous decorator (@...) and comment (#...) lines above the decl."""
    s = i
    while s > 0:
        t = lines[s - 1].strip()
        if not t:
            break
        if t.startswith("@") or t.startswith("#"):
            s -= 1
            continue
        break
    return s


def find_items(text: str, depth_before=None, depth_after=None, opens=None):
    lines = text.split("\n")
    items = []
    for i, raw in enumerate(lines):
        hit = _item_at(raw)
        if not hit:
            continue
        kind, name = hit
        items.append(Item(kind, name, _item_start(lines, i), i, _item_end(lines, i)))
    return items


def collect_imports(text: str, depth_before=None) -> str:
    lines = text.split("\n")
    out = []
    i = 0
    n = len(lines)
    while i < n:
        s = lines[i].strip()
        if re.match(r"^(?:import|from)\s+", s):
            block = [lines[i].rstrip()]
            depth = block[0].count("(") - block[0].count(")")
            i += 1
            while depth > 0 and i < n:
                nl = lines[i].rstrip()
                block.append(nl)
                depth += nl.count("(") - nl.count(")")
                i += 1
            out.append("\n".join(block))
        else:
            i += 1
    joined = "\n".join(out)
    return "\n".join(joined.split("\n")[:20])
