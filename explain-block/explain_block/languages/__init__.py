"""Language registry: suffix -> language id -> module (KEYWORDS, ROOT_MARKERS, find_items,
collect_imports)."""
from __future__ import annotations

from . import go, python, rust
from .base import Item

EXTENSIONS = {".rs": "rust", ".go": "go", ".py": "python", ".pyi": "python"}

_LANGUAGES = {"rust": rust, "go": go, "python": python}


def language_for_suffix(suffix: str) -> str | None:
    return EXTENSIONS.get(suffix)


def get(lang: str):
    return _LANGUAGES.get(lang)


__all__ = ["EXTENSIONS", "Item", "get", "language_for_suffix"]
