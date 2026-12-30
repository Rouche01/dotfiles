"""Language registry: suffix -> language id -> module (KEYWORDS, ROOT_MARKERS, find_items,
collect_imports)."""
from __future__ import annotations

from . import go, rust
from .base import Item

EXTENSIONS = {".rs": "rust", ".go": "go"}

_LANGUAGES = {"rust": rust, "go": go}


def language_for_suffix(suffix: str) -> str | None:
    return EXTENSIONS.get(suffix)


def get(lang: str):
    return _LANGUAGES.get(lang)


__all__ = ["EXTENSIONS", "Item", "get", "language_for_suffix"]
