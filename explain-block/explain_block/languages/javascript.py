"""JavaScript / TypeScript language support: brace-based item extraction and imports."""
from __future__ import annotations

import re

from . import base
from .base import Item

KEYWORDS = frozenset(
    "await break case catch class const continue debugger default delete do else enum export "
    "extends false finally for function if import in instanceof let new null return super "
    "switch this throw true try typeof var void while with yield async static get set public "
    "private protected readonly abstract override interface type of as namespace declare "
    "implements is keyof infer from".split()
)
ROOT_MARKERS = ("tsconfig.json", "jsconfig.json", "package.json")
INLAY_HINTS = True
INIT_OPTIONS = {}
LIVENESS_PROBE = True
PROBE_READINESS = True
# vtsls handles a monorepo root without a root tsconfig/package.json; accepting any
# ZED_WORKTREE_ROOT keeps the lspmux workspace key identical to Zed's window root.
WORKTREE_ROOT_OK = True
# vtsls returns no inlay hints unless TypeScript settings are supplied; this is answered to
# the server's workspace/configuration request (see LspClient).
LSP_CONFIGURATION = {
    "typescript": {
        "inlayHints": {
            "parameterNames": {"enabled": "all"},
            "parameterTypes": {"enabled": True},
            "variableTypes": {"enabled": True},
            "functionLikeReturnTypes": {"enabled": True},
            "propertyDeclarationTypes": {"enabled": True},
            "enumMemberValues": {"enabled": True},
        }
    }
}

_NAME = r"[A-Za-z_$][\w$]*"
_EXPORT = r"(?:export\s+)?(?:default\s+)?"
_MODS = (
    r"(?:(?:public|private|protected|static|async|readonly|override|abstract|declare)\s+)*"
)

_FUNC_RE = re.compile(r"^\s*" + _EXPORT + r"(?:async\s+)?function\s*\*?\s*(" + _NAME + r")")
_CLASS_RE = re.compile(r"^\s*" + _EXPORT + r"(?:abstract\s+)?class\s+(" + _NAME + r")")
_IFACE_RE = re.compile(r"^\s*(?:export\s+)?interface\s+(" + _NAME + r")")
_TYPE_RE = re.compile(r"^\s*(?:export\s+)?type\s+(" + _NAME + r")\s*=")
_ENUM_RE = re.compile(r"^\s*(?:export\s+)?(?:const\s+)?enum\s+(" + _NAME + r")")
_ARROW_RE = re.compile(
    r"^\s*(?:export\s+)?(?:const|let|var)\s+(" + _NAME + r")\s*(?::[^=]+)?=\s*"
    r"(?:async\s+)?(?:\([^)]*\)|" + _NAME + r")\s*(?::[^=]+)?=>"
)
_FN_EXPR_RE = re.compile(
    r"^\s*(?:export\s+)?(?:const|let|var)\s+(" + _NAME + r")\s*(?::[^=]+)?=\s*"
    r"(?:async\s+)?function\s*\*?\s*"
)
# Class member method / field arrow functions only exist at depth > 0.
_METHOD_RE = re.compile(
    r"^\s*" + _MODS + r"(?:\*\s*)?" + r"(" + _NAME + r")\s*(?:<[^>]*>)?\s*\([^)]*\)\s*"
    r"(?::[^{;]*)?\{"
)
_FIELD_ARROW_RE = re.compile(
    r"^\s*" + _MODS + r"#?(" + _NAME + r")\s*(?::[^=]+)?=\s*(?:async\s+)?"
    r"(?:\([^)]*\)|" + _NAME + r")\s*(?::[^=]+)?=>"
)
_FIELD_FN_RE = re.compile(
    r"^\s*" + _MODS + r"#?(" + _NAME + r")\s*(?::[^=]+)?=\s*(?:async\s+)?function\b"
)
_CONTROL_NAMES = frozenset(
    "if for while switch catch with return function await yield new delete typeof void do "
    "else try finally throw this super".split()
)
_STATEMENT_START = re.compile(
    r"^\s*(?:export|const|let|var|function|class|interface|type|enum|import)\b"
)


def _item_at(line: str, depth: int):
    """Return (kind, name) if `line` starts a declaration."""
    m = _FUNC_RE.match(line)
    if m:
        return "function", m.group(1)
    m = _CLASS_RE.match(line)
    if m:
        return "class", m.group(1)
    m = _IFACE_RE.match(line)
    if m:
        return "interface", m.group(1)
    m = _TYPE_RE.match(line)
    if m:
        return "type", m.group(1)
    m = _ENUM_RE.match(line)
    if m:
        return "enum", m.group(1)
    m = _ARROW_RE.match(line) or _FN_EXPR_RE.match(line)
    if m:
        return "function", m.group(1)
    if depth > 0:
        m = _METHOD_RE.match(line)
        if m:
            if m.group(1) in _CONTROL_NAMES:
                return None
            return "method", m.group(1)
        m = _FIELD_ARROW_RE.match(line) or _FIELD_FN_RE.match(line)
        if m:
            return "function", m.group(1)
    return None


def _attach_docs_js(lines, i: int) -> int:
    """Walk up over contiguous // comments, @decorators and /** ... */ JSDoc blocks."""
    s = i
    while s > 0:
        t = lines[s - 1].strip()
        if not t:
            break
        if t.startswith("//") or t.startswith("@"):
            s -= 1
            continue
        if t.endswith("*/"):
            j = s - 1
            steps = 0
            while j >= 0 and not lines[j].strip().startswith("/*"):
                j -= 1
                steps += 1
                if steps > 40:
                    j = -1
                    break
            if j >= 0:
                s = j
                continue
            break
        break
    return s


def _item_end_js(i, depth_before, depth_after, opens, lines) -> int:
    """End line of the declaration at line i.

    Block bodies (the declaration opens a brace that is still open at line end) use the
    brace matcher. Expression bodies (brace-less arrows, JSX arrows, type aliases) end at
    the statement terminator (`;` at base depth) or before the next declaration line.
    Headers may span several lines (multi-line parameter lists / return types), so scan
    forward instead of looking only at the next two lines."""
    n = len(lines)
    d0 = depth_before[i]
    limit = min(n, i + 60)
    for j in range(i, limit):
        if j == i and depth_after[i] == d0 and lines[i].rstrip().endswith(("}", "};")):
            return i  # one-line block: `constructor(...) {}`
        if j > i and depth_before[j] <= d0 and _STATEMENT_START.match(lines[j]):
            return j - 1
        if depth_after[j] > d0:
            # The declaration opened a block that is still open at the end of this line;
            # find the line where the depth returns to the declaration's level. (Do not use
            # base._item_end here: an inline object type in a multi-line signature like
            # `opts: { timeout: number },` would look like the body opener.)
            for k in range(j, n):
                if depth_after[k] <= d0:
                    return k
            return n - 1
        if depth_before[j] <= d0 and lines[j].rstrip().endswith(";"):
            return j
    for j in range(limit, n):
        if depth_before[j] <= d0 and _STATEMENT_START.match(lines[j]):
            return j - 1
        if depth_before[j] <= d0 and lines[j].rstrip().endswith(";"):
            return j
    return n - 1


_MULTILINE_METHOD_RE = re.compile(
    r"^\s*" + _MODS + r"(?:\*\s*)?" + r"(" + _NAME + r")\s*(?:<[^>]*>)?\s*\("
    r"[^{;]*\)\s*(?::[^{;]*)?\{"
)


def _multiline_method_at(lines, i, depth_before):
    """Detect a class method whose parameter list / return type spans lines (depth > 0)."""
    if depth_before[i] <= 0:
        return None
    parts = []
    for j in range(i, min(len(lines), i + 8)):
        part = lines[j].strip()
        if not part or part.startswith(("//", "/*", "*")):
            break
        parts.append(part)
        joined = " ".join(parts)
        if "{" in joined or ";" in joined:
            break
    joined = " ".join(parts)
    if "{" not in joined:
        return None
    m = _MULTILINE_METHOD_RE.match(joined)
    if not m or m.group(1) in _CONTROL_NAMES:
        return None
    return "method", m.group(1)


def find_items(text: str, depth_before=None, depth_after=None, opens=None):
    lines = text.split("\n")
    items = []
    if depth_before is None:
        return items
    for i, raw in enumerate(lines):
        hit = _item_at(raw, depth_before[i])
        if not hit:
            hit = _multiline_method_at(lines, i, depth_before)
        if not hit:
            continue
        kind, name = hit
        items.append(
            Item(
                kind,
                name,
                _attach_docs_js(lines, i),
                i,
                _item_end_js(i, depth_before, depth_after, opens, lines),
            )
        )
    return items


_IMPORT_START = re.compile(
    r"^\s*(?:import\s+(?!\()|export\s+.*\bfrom\b|(?:const|let|var)\s+\w+\s*=\s*require\()"
)


def _import_finished(block) -> bool:
    t = " ".join(line.strip() for line in block)
    if t.endswith(";"):
        return True
    if "require(" in t and t.endswith(")"):
        return True
    if re.search(r"\bfrom\s+['\"][^'\"]+['\"]$", t):
        return True
    if t.startswith("import") and t.endswith(("'", '"')) and " from " not in t:
        return True
    return False


def collect_imports(text: str, depth_before=None) -> str:
    lines = text.split("\n")
    out = []
    i = 0
    n = len(lines)
    while i < n:
        if _IMPORT_START.match(lines[i]):
            block = [lines[i].rstrip()]
            i += 1
            while i < n and not _import_finished(block):
                block.append(lines[i].rstrip())
                i += 1
            out.append("\n".join(block))
        else:
            i += 1
    joined = "\n".join(out)
    return "\n".join(joined.split("\n")[:20])
