import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from explain_block.render import render_gist

SAMPLE = (
    "Parses the config into a map, then hands it to the engine.\n"
    "\n"
    "Not obvious:\n"
    "- `entry(key).or_insert(0)` inserts 0 and returns `&mut` so the count mutates in place.\n"
    "- guess: the retry branch exists for flaky hosts only.\n"
    "\n"
    "Types: `Vec<String>`, `Option<&String>`\n"
)


class RenderGistTests(unittest.TestCase):
    def setUp(self):
        os.environ["NO_COLOR"] = "1"

    def tearDown(self):
        os.environ.pop("NO_COLOR", None)

    def test_no_ansi_and_structure(self):
        out = render_gist(SAMPLE, width=78)
        self.assertNotIn("\x1b", out)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("Parses the config"))
        self.assertIn("Not obvious:", lines)
        self.assertEqual(lines[lines.index("Not obvious:") - 1], "")
        bullet_lines = [ln for ln in lines if "•" in ln]
        self.assertEqual(len(bullet_lines), 2)
        # inline code backticks removed, punctuation kept attached
        self.assertIn("Vec<String>, Option<&String>", out)
        self.assertNotIn("`", out)
        self.assertIn("guess:", out)

    def test_wraps_to_width(self):
        out = render_gist(SAMPLE, width=60)
        for ln in out.splitlines():
            self.assertLessEqual(len(ln), 60, repr(ln))

    def test_bullet_continuation_indented(self):
        long_bullet = "Not obvious:\n- " + " ".join(["word"] * 30) + "\n"
        out = render_gist(long_bullet, width=40)
        lines = out.splitlines()
        bullet_idx = next(i for i, l in enumerate(lines) if "•" in l)
        self.assertTrue(len(lines) > bullet_idx + 1)
        for ln in lines[bullet_idx + 1 :]:
            self.assertTrue(ln.startswith("    "), repr(ln))


if __name__ == "__main__":
    unittest.main()
