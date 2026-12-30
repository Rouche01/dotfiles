import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from explain_block import languages
from explain_block.cli import innermost
from explain_block.languages.scanner import scan_structure

RUST_SRC = """\
use std::fs::File;
use std::io::{self, Read};

/// A config struct.
pub struct Config {
    pub path: String,
}

/// Parses the config.
pub async fn parse_config(path: &str) -> Result<Config, io::Error> {
    let f = File::open(path)?;
    Ok(Config { path: path.to_string() })
}

impl Config {
    pub fn load(&self) -> Result<String, io::Error> {
        let mut s = String::new();
        Ok(s)
    }
}
"""

GO_SRC = '''\
package main

import (
\t"fmt"
\t"os"
)

import "strings"

type Config struct {
\tPath string
}

func NewConfig(path string) *Config {
\treturn &Config{Path: path}
}

func (c *Config) Load() (string, error) {
\treturn os.ReadFile(c.Path)
}

var defaultPath = "config.toml"
const version = "1"
'''


PY_SRC = '''\
import os
from typing import (
    Optional,
    List,
)

CONST = 3


def plain(a: int, items: List[str]) -> Optional[str]:
    total = a + len(items)
    return str(total)


async def fetch(url: str) -> str:
    return url


@lru_cache(maxsize=8)
def cached(key: str) -> str:
    return key.upper()


class Service:
    """A service."""

    def __init__(self, name: str):
        self.name = name

    async def run(self, items: List[str]) -> None:
        for item in items:
            print(item)
        return None
'''


class LanguageRegistryTests(unittest.TestCase):
    def test_suffix_mapping(self):
        self.assertEqual(languages.language_for_suffix(".rs"), "rust")
        self.assertEqual(languages.language_for_suffix(".go"), "go")
        self.assertEqual(languages.language_for_suffix(".py"), "python")
        self.assertEqual(languages.language_for_suffix(".pyi"), "python")
        self.assertIsNone(languages.language_for_suffix(".txt"))

    def test_root_markers(self):
        self.assertEqual(languages.get("rust").ROOT_MARKERS, ("Cargo.toml",))
        self.assertEqual(languages.get("go").ROOT_MARKERS, ("go.mod",))
        self.assertIn("pyproject.toml", languages.get("python").ROOT_MARKERS)


class RustParsingTests(unittest.TestCase):
    def setUp(self):
        self.text = RUST_SRC
        self.depth_before, self.depth_after, self.opens = scan_structure(self.text)
        self.items = languages.get("rust").find_items(
            self.text, self.depth_before, self.depth_after, self.opens
        )

    def test_item_labels(self):
        self.assertEqual(
            sorted((i.kind, i.name) for i in self.items),
            sorted(
                [
                    ("struct", "Config"),
                    ("fn", "parse_config"),
                    ("impl", "Config"),
                    ("fn", "load"),
                ]
            ),
        )

    def test_doc_comment_included_in_start(self):
        item = next(i for i in self.items if i.name == "parse_config")
        line_text = self.text.split("\n")[item.start].strip()
        self.assertTrue(line_text.startswith("///"), line_text)

    def test_innermost_resolves_method_inside_impl(self):
        lines = self.text.split("\n")
        row = next(i + 1 for i, l in enumerate(lines) if "let mut s" in l)
        item = innermost(self.items, row)
        self.assertIsNotNone(item)
        self.assertEqual(item.name, "load")

    def test_imports(self):
        imports = languages.get("rust").collect_imports(self.text, self.depth_before)
        self.assertIn("use std::fs::File;", imports)
        self.assertIn("use std::io::{self, Read};", imports)
        self.assertNotIn("fn parse_config", imports)


class GoParsingTests(unittest.TestCase):
    def setUp(self):
        self.text = GO_SRC
        self.depth_before, self.depth_after, self.opens = scan_structure(self.text)
        self.items = languages.get("go").find_items(
            self.text, self.depth_before, self.depth_after, self.opens
        )

    def test_item_labels(self):
        self.assertEqual(
            sorted((i.kind, i.name) for i in self.items),
            sorted(
                [
                    ("type", "Config"),
                    ("func", "NewConfig"),
                    ("func", "Load"),
                    ("var", "defaultPath"),
                    ("const", "version"),
                ]
            ),
        )

    def test_imports(self):
        imports = languages.get("go").collect_imports(self.text, self.depth_before)
        self.assertIn('import (\n\t"fmt"\n\t"os"\n)', imports)
        self.assertIn('import "strings"', imports)


class PythonParsingTests(unittest.TestCase):
    def setUp(self):
        self.text = PY_SRC
        self.lines = self.text.split("\n")
        self.items = languages.get("python").find_items(self.text)

    def _item(self, name):
        return next(i for i in self.items if i.name == name)

    def test_item_labels(self):
        self.assertEqual(
            sorted((i.kind, i.name) for i in self.items),
            sorted(
                [
                    ("def", "plain"),
                    ("def", "fetch"),
                    ("def", "cached"),
                    ("class", "Service"),
                    ("def", "__init__"),
                    ("def", "run"),
                ]
            ),
        )

    def test_decorator_included_in_start(self):
        item = self._item("cached")
        self.assertTrue(self.lines[item.start].strip().startswith("@lru_cache"))
        self.assertTrue(self.lines[item.decl].strip().startswith("def cached"))

    def test_indentation_end(self):
        item = self._item("plain")
        self.assertIn("return str(total)", self.lines[item.end])
        self.assertNotIn("async def fetch", "\n".join(self.lines[item.start : item.end + 1]))

    def test_innermost_resolves_method_inside_class(self):
        row = next(i + 1 for i, l in enumerate(self.lines) if "print(item)" in l)
        item = innermost(self.items, row)
        self.assertIsNotNone(item)
        self.assertEqual(item.name, "run")

    def test_imports(self):
        imports = languages.get("python").collect_imports(self.text)
        self.assertIn("import os", imports)
        self.assertIn("from typing import (\n    Optional,\n    List,\n)", imports)
        self.assertNotIn("def plain", imports)


if __name__ == "__main__":
    unittest.main()
