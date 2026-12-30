"""Rust language support: item extraction and imports."""
from __future__ import annotations

import re

from . import base

KEYWORDS = frozenset(
    "as async await break const continue crate dyn else enum extern false fn for if impl in "
    "let loop match mod move mut pub ref return self Self static struct super trait true type "
    "unsafe use where while".split()
)
ROOT_MARKERS = ("Cargo.toml",)
INLAY_HINTS = True
INIT_OPTIONS = {"checkOnSave": False, "check": {"command": "off"}}
LIVENESS_PROBE = False

_RUST_ATTR = r"(?:#\[[^\]]*\]\s*)*"
_RUST_PUB = r"(?:pub(?:\s*\([^)]*\))?\s+)?"
_RUST_MODS = r"(?:(?:default|const|async|unsafe|extern(?:\s+\"[^\"]*\")?)\s+)*"

RUST_FN_RE = re.compile(
    r"^\s*" + _RUST_ATTR + _RUST_PUB + _RUST_MODS + r"fn\s+([A-Za-z_][A-Za-z0-9_]*)"
)
RUST_AGG_RE = re.compile(
    r"^\s*" + _RUST_ATTR + _RUST_PUB + r"(?:struct|enum|trait|union)\s+([A-Za-z_][A-Za-z0-9_]*)"
)
RUST_IMPL_RE = re.compile(r"^\s*" + _RUST_ATTR + r"(?:(?:unsafe|default)\s+)*impl\b(.*)$")
RUST_TYPE_RE = re.compile(
    r"^\s*" + _RUST_ATTR + _RUST_PUB + r"type\s+([A-Za-z_][A-Za-z0-9_]*)"
)
RUST_CONST_RE = re.compile(
    r"^\s*" + _RUST_ATTR + _RUST_PUB + r"const\s+([A-Za-z_][A-Za-z0-9_]*)"
)
RUST_STATIC_RE = re.compile(
    r"^\s*" + _RUST_ATTR + _RUST_PUB + r"static\s+(?:mut\s+)?([A-Za-z_][A-Za-z0-9_]*)"
)
RUST_MOD_RE = re.compile(
    r"^\s*" + _RUST_ATTR + _RUST_PUB + r"mod\s+([A-Za-z_][A-Za-z0-9_]*)"
)


def _strip_leading_generics(s: str) -> str:
    s = s.lstrip()
    if not s.startswith("<"):
        return s
    depth = 0
    for idx, ch in enumerate(s):
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
            if depth == 0:
                return s[idx + 1 :].lstrip()
    return s


def _rust_impl_name(line: str):
    m = RUST_IMPL_RE.match(line)
    if not m:
        return None
    rest = _strip_leading_generics(m.group(1))
    if " for " in f" {rest} ":
        _, _, after = f" {rest} ".partition(" for ")
        target = after
        # the part after `for` may itself carry a trailing `where ... {`
        target = target.split(" where ")[0].split("{")[0].strip()
    else:
        rest = rest.split(" where ")[0].split("{")[0].split("(")[0].strip()
        target = rest
    target = re.sub(r"<.*$", "", target).strip()
    if not target:
        return None
    name = target.split("::")[-1].strip()
    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
        return name
    return None


def _item_at(line: str):
    """Return (kind, name) if `line` starts a declaration."""
    m = RUST_FN_RE.match(line)
    if m:
        return "fn", m.group(1)
    m = RUST_AGG_RE.match(line)
    if m:
        kind = re.search(r"(struct|enum|trait|union)", line).group(1)
        return kind, m.group(1)
    name = _rust_impl_name(line)
    if name:
        return "impl", name
    for kind, rx in (
        ("type", RUST_TYPE_RE),
        ("const", RUST_CONST_RE),
        ("static", RUST_STATIC_RE),
        ("mod", RUST_MOD_RE),
    ):
        m = rx.match(line)
        if m:
            return kind, m.group(1)
    return None


def find_items(text: str, depth_before, depth_after, opens):
    return base.scan_items(text, _item_at, depth_before, depth_after, opens)


def collect_imports(text: str, depth_before) -> str:
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        if depth_before[i] == 0 and re.match(
            r"^\s*(?:pub(?:\s*\([^)]*\))?\s+)?use\s+", lines[i]
        ):
            stmt = lines[i].rstrip()
            while ";" not in stmt and i + 1 < len(lines):
                i += 1
                stmt += "\n" + lines[i].rstrip()
            out.append(stmt)
        i += 1
    joined = "\n".join(out)
    return "\n".join(joined.split("\n")[:20])
