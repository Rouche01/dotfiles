"""Brace-depth scanner shared by the brace-based languages (Rust, Go, JavaScript/TypeScript)."""
from __future__ import annotations


def _raw_string_end(text: str, i: int):
    """If a Rust raw string starts at i (r"...", r#"..."#, br#"..."#, ...), return end index."""
    n = len(text)
    j = i
    if j < n and text[j] == "b":
        j += 1
    if j >= n or text[j] != "r":
        return None
    j += 1
    hashes = 0
    while j < n and text[j] == "#":
        hashes += 1
        j += 1
    if j >= n or text[j] != '"':
        return None
    term = '"' + "#" * hashes
    end = text.find(term, j + 1)
    if end == -1:
        return None
    return end + len(term)


JS_LANGS = ("javascript", "javascriptreact", "typescript", "typescriptreact")


def scan_structure(text: str, lang: str | None = None):
    """Brace depth per line, ignoring braces inside comments and string/char literals.
    `lang` switches single quotes from Rust char-literal to JS string semantics."""
    js = lang in JS_LANGS
    lines = text.split("\n")
    n_lines = len(lines)
    depth_before = [0] * n_lines
    depth_after = [0] * n_lines
    opens = [False] * n_lines

    depth = 0
    line = 0
    i = 0
    n = len(text)

    def newline():
        nonlocal line
        if line < n_lines:
            depth_after[line] = depth
        line += 1
        if line < n_lines:
            depth_before[line] = depth

    while i < n:
        c = text[i]
        if c == "\n":
            newline()
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            bd = 1
            while i < n and bd > 0:
                if text.startswith("/*", i):
                    bd += 1
                    i += 2
                elif text.startswith("*/", i):
                    bd -= 1
                    i += 2
                elif text[i] == "\n":
                    newline()
                    i += 1
                else:
                    i += 1
            continue
        if c in ("r", "b"):
            prev = text[i - 1] if i > 0 else ""
            if not (prev.isalnum() or prev == "_"):
                end = _raw_string_end(text, i)
                if end is not None:
                    while i < end:
                        if text[i] == "\n":
                            newline()
                        i += 1
                    continue
        if c == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 1
                    if i < n and text[i] == "\n":
                        newline()
                    i += 1
                elif text[i] == "\n":
                    newline()
                    i += 1
                else:
                    i += 1
            i += 1
            continue
        if c == "`":  # Go raw string
            i += 1
            while i < n and text[i] != "`":
                if text[i] == "\n":
                    newline()
                i += 1
            i += 1
            continue
        if c == "'":  # char literal vs Rust lifetime; JS single-quoted string
            if js:
                i += 1
                while i < n and text[i] != "'":
                    if text[i] == "\\":
                        i += 1
                        if i < n and text[i] == "\n":
                            newline()
                        i += 1
                    elif text[i] == "\n":
                        newline()
                        i += 1
                    else:
                        i += 1
                i += 1
                continue
            if i + 2 < n and text[i + 2] == "'" and text[i + 1] != "\\":
                i += 3
                continue
            if i + 3 < n and text[i + 1] == "\\" and text[i + 3] == "'":
                i += 4
                continue
            j = text.find("'", i + 1)
            if j != -1 and j - i <= 12 and "\n" not in text[i:j]:
                i = j + 1
                continue
            i += 1
            continue
        if c == "{":
            depth += 1
            opens[line] = True
            i += 1
            continue
        if c == "}":
            depth -= 1
            i += 1
            continue
        i += 1

    if line < n_lines:
        depth_after[line] = depth
    return depth_before, depth_after, opens
