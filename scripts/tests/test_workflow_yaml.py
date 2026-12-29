"""Tests of the workflow reader. scripts/compare_with_pyyaml.py compares it with PyYAML; CI runs that."""
import time
import unittest
from pathlib import Path

import support  # noqa: F401  (puts scripts/ on the path)
import workflow_yaml
from workflow_yaml import WorkflowError, loads

FORMS = Path(__file__).resolve().parent / "fixtures" / "yaml" / "forms.yml"


class ReaderTests(unittest.TestCase):
    def test_forms_of_workflows(self):
        data = loads(FORMS.read_text(encoding="utf-8"))
        self.assertEqual(data["name"], 'Forms: a "test" \u00e9')
        self.assertEqual(data["on"], {"pull_request": {"types": ["opened", "synchronize", "reopened"], "branches": ["main", "release/**"]},
                                      "schedule": [{"cron": "17 3 * * 1"}], "workflow_dispatch": {}})
        self.assertEqual(data["env"], {"A": "1", "B": "it's", "C": ["x", {"d": "e"}], "F": ""})
        one = data["jobs"]["one"]
        self.assertEqual(one["if"], "github.event_name == 'push' && github.ref == 'refs/heads/main'")
        self.assertEqual([step["run"] for step in one["steps"] if "run" in step],
                         ['echo "a: b"\n\necho \'#x\'   # text\n', "first second\nthird\n  more\nfourth", "end\n\n", "text\n"])
        self.assertEqual((one["steps"][3], one["steps"][4], one["needs"]), (["nested", "list"], {"uses": "a/b@c"}, ["a", "b"]))
        self.assertEqual(data["jobs"]["two"]["with"], {"empty": "", "url": "https://example.com/a#b", "time": "12:30"})

    def test_lines(self):
        data = loads("a: 1\n\nb:\n  # text\n  c: [x,\n    y]\n  d:\n    - e\n    - f: 1\n")
        self.assertEqual((data.lines, data["b"].lines, data["b"]["c"].lines, data["b"]["d"].lines), ({"a": 1, "b": 3}, {"c": 5, "d": 7}, [5, 6], [8, 9]))

    def test_what_is_refused(self):
        for text in ("a: &x 1", "a: *x", "a: !!str 1", "a:\n  <<: b", "%YAML 1.2\n---\na: 1", "a: 1\n---\nb: 2", "a: 1\na: 2", "a: {b: 1, b: 2}", "\ta: 1", "a:\n\tb: 1",
                     "a: b: c", "a: 'b\n  c'", "a: 'b' c", 'a: "\\q"', "a: [b", "a: [b,,c]", "a: [b c: d]", "a: {b}", "a: b\n  c: d", "a: 1\n b: 2", "a:\n  b: 1\n c: 2",
                     "- a\nb: 1", "text", "a: @b", "a: \x01", "a: |x\n  b", "a: |\n    b\n  c", "a: b # c\n  d", "a: " + "[" * 50, "a: \ud800"):
            with self.subTest(text), self.assertRaises(WorkflowError):
                loads(text)

    def test_an_error_names_the_line(self):
        with self.assertRaises(WorkflowError) as caught:
            loads("a: 1\nb:\n  - c\n  - *d\n")
        self.assertEqual(caught.exception.line, 4)

    def test_long_input_is_fast(self):
        size, start = 100_000, time.monotonic()
        for text in ("a: b" + " " * size + "c", "k:\n  a" + " " * size + "b", "a: >\n  x\n" + "   \n" * size + "  y\n", "a: [" + "b " * size + "]", "a: '" + "''" * size + "'"):
            loads(text)
        self.assertLess(time.monotonic() - start, 5)

    def test_windows_line_ends(self):
        self.assertEqual(loads("\ufeffa: |\r\n  b\r\nc: d\r\n"), {"a": "b\n", "c": "d"})

    def test_empty(self):
        self.assertEqual((loads(""), loads("# text\n"), loads("---\n")), ("", "", ""))
        self.assertIsInstance(loads("a: 1"), workflow_yaml.Map)


if __name__ == "__main__":
    unittest.main()
