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


TS_SRC = '''\
import { readFile } from "node:fs";
import {
  join,
  resolve,
} from "node:path";

type Handler = (msg: string) => void;

interface Config {
  name: string;
  retries: number;
}

enum Mode {
  Fast,
  Slow,
}

/**
 * Greets a user.
 */
export function greet(name: string): string {
  const template = `hello {name} ${name}`;
  return template;
}

export const handleClick = async (e: MouseEvent): Promise<void> => {
  console.log(e.type);
};

export class Service {
  private count = 0;

  constructor(private name: string) {}

  async run(items: string[]): Promise<void> {
    for (const item of items) {
      console.log(item);
    }
  }

  log = (msg: string) => {
    console.log(this.name, msg);
  };
}
'''


class LanguageRegistryTests(unittest.TestCase):
    def test_suffix_mapping(self):
        self.assertEqual(languages.language_for_suffix(".rs"), "rust")
        self.assertEqual(languages.language_for_suffix(".go"), "go")
        self.assertEqual(languages.language_for_suffix(".py"), "python")
        self.assertEqual(languages.language_for_suffix(".pyi"), "python")
        self.assertEqual(languages.language_for_suffix(".js"), "javascript")
        self.assertEqual(languages.language_for_suffix(".mjs"), "javascript")
        self.assertEqual(languages.language_for_suffix(".cjs"), "javascript")
        self.assertEqual(languages.language_for_suffix(".jsx"), "javascriptreact")
        self.assertEqual(languages.language_for_suffix(".ts"), "typescript")
        self.assertEqual(languages.language_for_suffix(".mts"), "typescript")
        self.assertEqual(languages.language_for_suffix(".cts"), "typescript")
        self.assertEqual(languages.language_for_suffix(".tsx"), "typescriptreact")
        self.assertIsNone(languages.language_for_suffix(".txt"))

    def test_js_ts_share_one_module(self):
        mods = {languages.get(lang) for lang in ("javascript", "javascriptreact", "typescript", "typescriptreact")}
        self.assertEqual(len(mods), 1)
        self.assertIs(languages.get("typescript"), languages.get("javascript"))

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


class JavaScriptParsingTests(unittest.TestCase):
    def setUp(self):
        self.text = TS_SRC
        self.lines = self.text.split("\n")
        depth_before, depth_after, opens = scan_structure(self.text, "typescript")
        self.items = languages.get("typescript").find_items(self.text, depth_before, depth_after, opens)

    def _item(self, name):
        return next(i for i in self.items if i.name == name)

    def test_item_labels(self):
        self.assertEqual(
            sorted((i.kind, i.name) for i in self.items),
            sorted(
                [
                    ("type", "Handler"),
                    ("interface", "Config"),
                    ("enum", "Mode"),
                    ("function", "greet"),
                    ("function", "handleClick"),
                    ("class", "Service"),
                    ("method", "constructor"),
                    ("method", "run"),
                    ("function", "log"),
                ]
            ),
        )

    def test_jsdoc_included_in_start(self):
        item = self._item("greet")
        self.assertTrue(self.lines[item.start].strip().startswith("/**"))
        self.assertTrue(self.lines[item.decl].strip().startswith("export function greet"))

    def test_template_literal_braces_do_not_break_span(self):
        item = self._item("greet")
        self.assertIn("return template;", self.lines[item.end - 1])
        self.assertEqual(self.lines[item.end].strip(), "}")

    def test_arrow_function_span(self):
        item = self._item("handleClick")
        self.assertIn("console.log(e.type);", self.lines[item.end - 1])
        self.assertEqual(self.lines[item.end].strip(), "};")

    def test_innermost_resolves_method_inside_class(self):
        row = next(i + 1 for i, l in enumerate(self.lines) if "console.log(item)" in l)
        item = innermost(self.items, row)
        self.assertIsNotNone(item)
        self.assertEqual(item.name, "run")

    def test_imports(self):
        imports = languages.get("typescript").collect_imports(self.text)
        self.assertIn('import { readFile } from "node:fs";', imports)
        self.assertIn("import {\n  join,\n  resolve,\n} from \"node:path\";", imports)
        self.assertNotIn("export function greet", imports)

    def _parse(self, src, lang="typescript"):
        depth_before, depth_after, opens = scan_structure(src, lang)
        return languages.get(lang).find_items(src, depth_before, depth_after, opens)

    def test_multiline_signature_function_span(self):
        src = (
            "export async function load(\n"
            "  url: string,\n"
            "  opts: { timeout: number },\n"
            "): Promise<string> {\n"
            "  const res = await fetch(url);\n"
            "  return await res.text();\n"
            "}\n"
        )
        items = self._parse(src)
        item = next(i for i in items if i.name == "load")
        self.assertEqual(item.kind, "function")
        self.assertEqual(item.end, 6)  # the closing `}` line, not the first `;` in the body

    def test_brace_less_jsx_arrow_span(self):
        src = (
            "const Badge = ({ label }: { label: string }) => (\n"
            "  <span className={cls}>{label}</span>\n"
            ");\n"
            "const next = 1;\n"
        )
        items = self._parse(src, "typescriptreact")
        item = next(i for i in items if i.name == "Badge")
        self.assertEqual(item.end, 2)  # the `);` line, not the inline `{cls}` line

    def test_block_arrow_span(self):
        src = (
            "const f = (x: number) => {\n"
            "  return x + 1;\n"
            "};\n"
            "const after = 1;\n"
        )
        items = self._parse(src)
        item = next(i for i in items if i.name == "f")
        self.assertEqual(item.end, 2)

    def test_type_alias_object_span(self):
        src = (
            "type X = {\n"
            "  a: string;\n"
            "};\n"
            "const after = 1;\n"
        )
        items = self._parse(src)
        item = next(i for i in items if i.name == "X")
        self.assertEqual(item.end, 2)

    def test_multiline_method_signature_detected(self):
        src = (
            "class A {\n"
            "  async load(\n"
            "    url: string,\n"
            "  ): Promise<void> {\n"
            "    await fetch(url);\n"
            "  }\n"
            "}\n"
        )
        items = self._parse(src)
        method = next(i for i in items if i.name == "load")
        self.assertEqual(method.kind, "method")
        self.assertEqual(method.decl, 1)
        self.assertEqual(method.end, 5)
        self.assertEqual(innermost(items, 4).name, "load")

    def test_multiline_method_does_not_capture_control_flow(self):
        src = (
            "class B {\n"
            "  run(items: number[]): void {\n"
            "    if (\n"
            "      items.length > 0\n"
            "    ) {\n"
            "      switch (items[0]) {\n"
            "        default:\n"
            "          break;\n"
            "      }\n"
            "    }\n"
            "  }\n"
            "}\n"
        )
        names = {(i.kind, i.name) for i in self._parse(src)}
        self.assertEqual(names, {("class", "B"), ("method", "run")})


class JsScannerTests(unittest.TestCase):
    def test_single_quoted_string_across_newline_keeps_depth(self):
        src = "const s = 'line1\nline2';\nfunction f() {\n  return 1;\n}\n"
        depth_before, depth_after, opens = scan_structure(src, "typescript")
        self.assertEqual(depth_after, [0, 0, 1, 1, 0, 0])  # trailing newline adds an empty line
        self.assertEqual(len(depth_before), 6)


class _FakeClient:
    """Minimal LspClient stand-in for pure-function tests."""

    def __init__(self, responses=None):
        self.notifications = []
        self.stderr_lines = []
        self.responses = responses or {}

        class _Proc:
            def poll(self):
                return None

        self.proc = _Proc()

    def request(self, method, params, timeout=20):
        outcome = self.responses.get(method, TimeoutError(method))
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def stderr_tail(self):
        return ""


class _CollectFactsTests(unittest.TestCase):
    def test_hover_timeout_on_go_raises_lsp_unresponsive(self):
        from explain_block import lsp_facts
        from explain_block.lsp_client import LspUnresponsive

        lines = [
            "package main",
            "func f() {",
            "  value := compute()",
            "  result := value",
            "}",
        ]
        with self.assertRaises(LspUnresponsive):
            lsp_facts._collect_facts(_FakeClient(), "file:///tmp/x.go", lines, 2, 5, "go", [])

    def test_probe_mode_without_candidates_accepts_document_symbol(self):
        from explain_block import lsp_client

        fake = _FakeClient(
            responses={
                "textDocument/documentSymbol": {
                    "jsonrpc": "2.0",
                    "result": [{"name": "foo"}],
                }
            }
        )
        diags, info = lsp_client._await_ready(
            fake,
            "file:///tmp/x.ts",
            require_idle=False,
            timeout_s=5,
            probe_positions=[],  # probe mode but no hover-able tokens
        )
        self.assertIsNone(diags)
        self.assertTrue(info.get("ready"))


if __name__ == "__main__":
    unittest.main()
