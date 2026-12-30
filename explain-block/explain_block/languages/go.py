"""Go language support: item extraction and imports."""
from __future__ import annotations

import re

from . import base

KEYWORDS = frozenset(
    "break case chan const continue default defer else fallthrough for func go goto if import "
    "interface map package range return select struct switch type var true false nil iota".split()
)
ROOT_MARKERS = ("go.mod",)
INLAY_HINTS = False
INIT_OPTIONS = {}
LIVENESS_PROBE = False

GO_FUNC_RE = re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)")
GO_TYPE_RE = re.compile(r"^\s*type\s+([A-Za-z_][A-Za-z0-9_]*)")
GO_VAR_CONST_RE = re.compile(r"^\s*(?:var|const)\s+([A-Za-z_][A-Za-z0-9_]*)")


def _item_at(line: str):
    """Return (kind, name) if `line` starts a declaration."""
    m = GO_FUNC_RE.match(line)
    if m:
        return "func", m.group(1)
    m = GO_TYPE_RE.match(line)
    if m:
        return "type", m.group(1)
    m = GO_VAR_CONST_RE.match(line)
    if m:
        kind = "var" if line.lstrip().startswith("var") else "const"
        return kind, m.group(1)
    return None


def find_items(text: str, depth_before, depth_after, opens):
    return base.scan_items(text, _item_at, depth_before, depth_after, opens)


def collect_imports(text: str, depth_before) -> str:
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        l = lines[i]
        if re.match(r"^\s*import\s*\(", l):
            block = [l.rstrip()]
            i += 1
            while i < len(lines):
                block.append(lines[i].rstrip())
                if lines[i].strip().startswith(")"):
                    break
                i += 1
            out.append("\n".join(block))
        elif re.match(r'^\s*import\s+"', l):
            out.append(l.rstrip())
        i += 1
    joined = "\n".join(out)
    return "\n".join(joined.split("\n")[:20])
