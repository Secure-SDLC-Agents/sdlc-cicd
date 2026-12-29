"""A copy of the example pipeline in a temporary folder, for the tests of cicd-check."""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cicd_check  # noqa: E402
import cicd_files as files  # noqa: E402

GOOD = Path(__file__).resolve().parent / "fixtures" / "good-app"
CI, DEPLOY = ".github/workflows/ci.yml", ".github/workflows/deploy.yml"


def call(*arguments):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = cicd_check.main(list(arguments))
    return code, json.loads(output.getvalue())


class PipelineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = Path(folder.name).resolve()
        shutil.copytree(GOOD, self.app, dirs_exist_ok=True)

    def write(self, name, text):
        path = self.app / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def edit(self, name, old, new, count=1):
        text = (self.app / name).read_text(encoding="utf-8")
        self.assertEqual(text.count(old), count, old)
        self.write(name, text.replace(old, new))

    def check(self, *arguments):
        return call("--project", str(self.app), *arguments)

    def problems(self, control):
        """The problems of one control. The other control must pass."""
        code, result = self.check()
        own = [item["problem"] for item in result["problems"] if item["control"] == control]
        self.assertEqual(len(own), len(result["problems"]), result["problems"])
        self.assertEqual(code, 1 if own else 0)
        self.assertEqual({item["id"]: item["status"] for item in result["controls"]}[control], "fail" if own else "pass")
        return own
