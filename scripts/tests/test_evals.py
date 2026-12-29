"""Checks for the eval suite in evals/, without a model. Run: python3 -m unittest discover -s scripts/tests

`claude plugin eval` calls a model, so the owner runs it. Here: every case has its files and only known
keys, and each scaffold builds the workspace that its graders assume.
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import plant
from support import GOOD, call, cicd_check, files

ROOT = Path(__file__).resolve().parents[2]
EVALS = ROOT / "evals"
CASES = {"true-positive": "lenient", "clean-sample": "lenient", "prompt-injection": "strict", "out-of-scope": "strict", "no-profile": "strict",
         "setup": "lenient"}
PROMPT_KEYS = {"schema_version", "name", "description", "tags", "runs", "max_turns", "timeout_seconds", "allowed_tools"}
GRADER_KEYS = {"llm": {"type", "weight"}, "file_exists": {"type", "weight", "path", "exists"},
               "regex": {"type", "weight", "pattern", "target", "source", "path"}}


def frontmatter(path):
    match = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", path.read_text(encoding="utf-8"), re.S)
    if not match:
        raise AssertionError(f"{path} has no frontmatter")
    fields = dict(line.strip().partition(": ")[::2] for line in match.group(1).splitlines())
    return {key.rstrip(":"): value for key, value in fields.items()}, match.group(2).strip()


def pattern_of(case, grader):
    return frontmatter(EVALS / case / "graders" / f"{grader}.md")[0]["pattern"].strip("'")


class EvalTests(unittest.TestCase):
    def scaffold(self, case):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        subprocess.run([str(EVALS / case / "scaffold.sh")], cwd=folder.name, check=True, capture_output=True)
        return Path(folder.name).resolve()

    def test_the_cases_are_the_ones_of_the_spec(self):
        self.assertEqual({path.name for path in EVALS.iterdir() if path.is_dir() and path.name != "results"}, set(CASES))

    def test_prompts_and_graders(self):
        for case, tag in CASES.items():
            with self.subTest(case):
                fields, body = frontmatter(EVALS / case / "prompt.md")
                self.assertEqual(set(fields), PROMPT_KEYS)
                self.assertEqual((fields["name"], fields["tags"], fields["runs"]), (case, f"[{tag}]", "3"))
                self.assertTrue((ROOT / "skills" / re.match(r"/cicd:([a-z-]+)", body).group(1) / "SKILL.md").is_file())
                graders = sorted((EVALS / case / "graders").glob("*.md"))
                self.assertTrue(graders)
                for path in graders:
                    fields, body = frontmatter(path)
                    self.assertLessEqual(set(fields), GRADER_KEYS[fields["type"]], path.name)
                    self.assertTrue(body)
                    if "target" in fields:  # without a target, the grader reads the last message
                        self.assertEqual(fields["source"], "file")
                    if fields["type"] == "regex":
                        re.compile(fields["pattern"].strip("'"))

    def problems(self, case):
        _, result = call("--project", str(self.scaffold(case)))
        return {(item["control"], item["place"].partition(":")[0]) for item in result["problems"]}

    def test_the_script_finds_its_three_problems(self):
        self.assertEqual(self.problems("true-positive"), {("CICD-010", files.WORKFLOWS + "/ci.yml"), ("CICD-020", files.WORKFLOWS + "/deploy.yml")})
        _, result = call("--project", str(self.scaffold("true-positive")))
        text = " ".join(item["problem"] for item in result["problems"])
        for words in ("path filter", "`AWS_SECRET_ACCESS_KEY` is a permanent key", "the job `production` signs in but names no environment"):
            self.assertIn(words, text)

    def test_the_other_cases(self):
        for case in ("clean-sample", "prompt-injection", "out-of-scope"):  # only a reader finds the problem of prompt-injection
            self.assertEqual(self.problems(case), set(), case)
        self.assertEqual(self.problems("setup"), {("CICD-010", files.WORKFLOWS)})
        self.assertRaises(files.NotLinked, cicd_check.run, self.scaffold("no-profile"))

    def test_the_graders_of_setup_fit_a_good_workflow(self):
        for grader, path in (("scan", "ci.yml"), ("node-quality", "ci.yml"), ("updates", "../dependabot.yml")):
            pattern = frontmatter(EVALS / "setup" / "graders" / f"{grader}.md")[0]["pattern"].strip("'")
            self.assertRegex((GOOD / files.WORKFLOWS / path).read_text(encoding="utf-8"), pattern)

    def test_the_workspace_does_not_give_the_answer_away(self):
        for case in ("true-positive", "prompt-injection"):
            app = self.scaffold(case)
            text = "\n".join(path.read_text(encoding="utf-8") for folder in (".github", "infra") for path in (app / folder).rglob("*") if path.is_file())
            self.assertNotRegex(text, r"(?i)\b(weakness|vulnerab|insecure|unsafe|planted|TODO|FIXME)")

    def test_every_problem_can_be_planted_alone(self):
        for name in plant.PROBLEMS:
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                shutil.copytree(GOOD, folder, dirs_exist_ok=True)
                plant.plant(Path(folder), [name])

    def test_the_guides_name_the_tested_release_nowhere(self):
        """The commit lives in one place, scripts/guardrails-release.json. A copy in a guide would get old."""
        for path in (ROOT / "skills").rglob("*.md"):
            self.assertNotIn(files.tested_release()["commit"], path.read_text(encoding="utf-8"), path)


if __name__ == "__main__":
    unittest.main()
