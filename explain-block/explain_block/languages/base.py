"""Shared language-support machinery: the Item type and the brace-based item span helpers."""
from __future__ import annotations


class Item:
    __slots__ = ("kind", "name", "start", "decl", "end")

    def __init__(self, kind: str, name: str, start: int, decl: int, end: int):
        self.kind = kind      # e.g. "fn", "struct", "impl", "func"
        self.name = name
        self.start = start    # 0-based first line, including preceding docs/attributes
        self.decl = decl      # 0-based line of the declaration itself
        self.end = end        # 0-based last line of the item

    @property
    def label(self) -> str:
        return f"{self.kind} {self.name}".strip()


def _attach_docs(i: int, lines) -> int:
    s = i
    while s > 0:
        t = lines[s - 1].strip()
        if not t:
            break
        if t.startswith("//") or t.startswith("#[") or t.startswith("#!["):
            s -= 1
            continue
        break
    return s


def _item_end(i: int, depth_before, depth_after, opens, lines) -> int:
    n = len(lines)
    d0 = depth_before[i]
    for j in range(i, n):
        if opens[j]:
            for k in range(j, n):
                if depth_after[k] <= d0:
                    return k
            return n - 1
        if ";" in lines[j] and depth_after[j] == d0:
            return j
        if j - i > 12:
            return j
    return n - 1


def scan_items(text: str, item_at, depth_before, depth_after, opens):
    """Build the Item list from a per-language `item_at(line) -> (kind, name) | None`."""
    lines = text.split("\n")
    items = []
    for i, raw in enumerate(lines):
        hit = item_at(raw)
        if not hit:
            continue
        kind, name = hit
        # Local const/static/type/var inside a body are not the item the cursor is in.
        if kind in ("type", "const", "var", "static", "mod") and depth_before[i] != 0:
            continue
        end = _item_end(i, depth_before, depth_after, opens, lines)
        start = _attach_docs(i, lines)
        items.append(Item(kind, name, start, i, end))
    return items
