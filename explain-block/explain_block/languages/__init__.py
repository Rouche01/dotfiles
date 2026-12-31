"""Language registry: suffix -> language id -> module (KEYWORDS, ROOT_MARKERS, find_items,
collect_imports)."""
from __future__ import annotations

from . import go, javascript, python, rust
from .base import Item

EXTENSIONS = {
    ".rs": "rust",
    ".go": "go",
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascriptreact",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "typescriptreact",
}

_LANGUAGES = {
    "rust": rust,
    "go": go,
    "python": python,
    "javascript": javascript,
    "javascriptreact": javascript,
    "typescript": javascript,
    "typescriptreact": javascript,
}


def language_for_suffix(suffix: str) -> str | None:
    return EXTENSIONS.get(suffix)


def get(lang: str):
    return _LANGUAGES.get(lang)


__all__ = ["EXTENSIONS", "Item", "get", "language_for_suffix"]
