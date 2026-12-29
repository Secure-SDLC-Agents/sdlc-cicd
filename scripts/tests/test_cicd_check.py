import os
import subprocess
import unittest
from unittest import mock

from support import CI, DEPLOY, PipelineTest, cicd_check, files

RELEASE = files.tested_release()


class GuardrailTests(PipelineTest):
    def problems_of_ci(self, old, new, count=1):
        self.edit(CI, old, new, count)
        return self.problems("CICD-010")

    def test_the_example_passes(self):
        _, result = self.check()
        self.assertEqual((self.problems("CICD-010"), result["notes"], result["guardrails"]["scan.yml"]["version"]), ([], [], RELEASE["version"]))

    def test_without_the_calls(self):
        (self.app / CI).unlink()
        self.assertEqual(len(self.problems("CICD-010")), 2)
        self.edit(".sdlc/profile.yaml", "typescript", "python")
        self.assertIn("scan.yml", " ".join(self.problems("CICD-010")))
        self.assertEqual(len(self.problems("CICD-010")), 1)

    def test_the_call_of_another_owner_does_not_count(self):
        self.assertIn("no job calls", self.problems_of_ci("Secure-SDLC-Agents/", "someone-else/", 2)[0])

    def test_a_tag_or_a_short_commit_is_no_pin(self):
        for ref in ("v0.1.0", RELEASE["commit"][:12], "main"):
            with self.subTest(ref):
                self.edit(CI, "scan.yml@" + RELEASE["commit"], "scan.yml@" + ref)
                self.assertIn("not pinned", self.problems("CICD-010")[0])
                self.edit(CI, "scan.yml@" + ref, "scan.yml@" + RELEASE["commit"])

    def test_triggers(self):
        event = "  pull_request:\n  push:\n    branches: [main]\n"
        good = ("  pull_request: {}\n  push:\n", "  pull_request:\n    branches: ['**']\n  push:\n    branches: [ma*]\n", "  pull_request:\n    types: [opened, synchronize, reopened, labeled]\n  push:\n",
                "  pull_request:\n    branches-ignore: [old/**]\n  push:\n    branches: [main]\n    tags: [v*]\n")
        bad = {"  push:\n": "does not run on pull requests", "  pull_request:\n": "does not run on pushes to main", "  pull_request_target:\n  push:\n": "does not run on pull requests",
               "  pull_request:\n    paths: [src/**]\n  push:\n": "path filter", "  pull_request:\n  push:\n    paths-ignore: [docs/**]\n": "path filter",
               "  pull_request:\n    types: [opened]\n  push:\n": "leaves out new commits", "  pull_request:\n    branches: [release/*]\n  push:\n": "branch filter",
               "  pull_request:\n    branches: ['**', '!main']\n  push:\n": "branch filter", "  pull_request:\n    branches-ignore: ['m*']\n  push:\n": "branch filter",
               "  pull_request:\n  push:\n    tags: [v*]\n": "only for tags"}
        for text in good:
            with self.subTest(text):
                self.edit(CI, event, text)
                self.assertEqual(self.problems("CICD-010"), [])
                self.edit(CI, text, event)
        for text, problem in bad.items():
            with self.subTest(text):
                self.edit(CI, event, text)
                self.assertIn(problem, self.problems("CICD-010")[0])
                self.edit(CI, text, event)
        self.edit(CI, "on:\n" + event, "on: [pull_request, push]\n")
        self.assertEqual(self.problems("CICD-010"), [])

    def test_the_default_branch_of_the_local_copy(self):
        for command in (["init", "-q"], ["update-ref", "refs/remotes/origin/trunk", self.commit()], ["symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk"]):
            subprocess.run(["git", "-C", str(self.app), *command], check=True)
        self.assertIn("branch filter leaves out pushes to trunk", self.problems("CICD-010")[0])

    def commit(self):
        subprocess.run(["git", "-C", str(self.app), "init", "-q"], check=True)
        tree = subprocess.run(["git", "-C", str(self.app), "write-tree"], check=True, capture_output=True, text=True).stdout.strip()
        command = ["git", "-C", str(self.app), "-c", "user.name=test", "-c", "user.email=test@example.com", "commit-tree", tree, "-m", "x"]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

    def test_a_job_that_can_be_skipped(self):
        job = "  scan:\n"
        for more, problem in (("    if: github.actor != 'dependabot[bot]'\n", "has an `if`"), ("    needs: node-quality\n", "waits for other jobs")):
            with self.subTest(problem):
                self.edit(CI, job, job + more)
                self.assertIn(problem, self.problems("CICD-010")[0])
                self.edit(CI, job + more, job)
        self.edit(CI, job, job + "    if: ${{ always() }}\n    needs: node-quality\n")
        self.assertEqual(self.problems("CICD-010"), [])

    def test_a_second_good_call_is_enough(self):
        text = (self.app / CI).read_text(encoding="utf-8")
        self.write(".github/workflows/nightly.yaml", text.replace("  pull_request:\n  push:\n    branches: [main]\n", "  schedule:\n    - cron: '1 1 * * *'\n"))
        self.assertEqual(self.problems("CICD-010"), [])

    def test_a_file_that_cannot_be_read_fails_both(self):
        self.write(".github/workflows/x.yml", "a: &b 1\n")
        _, result = self.check()
        self.assertEqual([control["status"] for control in result["controls"]], ["fail", "fail"])
        self.assertIn("line 1", result["problems"][0]["problem"])

    def test_a_link_is_not_followed(self):
        (self.app / CI).rename(self.app / "ci.yml")
        os.symlink(self.app / "ci.yml", self.app / CI)
        self.assertIn("symbolic link", self.check()[1]["problems"][0]["problem"])

    def test_nothing_updates_the_pins(self):
        self.edit(".github/dependabot.yml", "github-actions", "docker")
        self.assertIn("Nothing updates", self.check()[1]["notes"][0])
        self.write("renovate.json", "{}")
        self.assertEqual(self.check()[1]["notes"], [])


class OnlineTests(PipelineTest):
    def online(self, answer, code=0):
        with mock.patch.object(cicd_check.subprocess, "run", return_value=subprocess.CompletedProcess([], code, answer, "")), \
                mock.patch.object(files, "default_branch", return_value="main"):
            return self.check("--online")[1]

    def test_releases(self):
        other = "a" * 40
        tag = f"{other}\trefs/tags/v0.1.0\n{RELEASE['commit']}\trefs/tags/v0.1.0^{{}}\n"
        self.assertEqual((self.online(tag)["verdict"], self.online(tag)["online"]), ("pass", {"releases": ["v0.1.0"]}))
        self.assertIn("is no release", self.online(f"{other}\trefs/tags/v0.1.0\n{RELEASE['commit']}\trefs/tags/test\n")["problems"][0]["problem"])
        self.assertIn("the commit is v0.2.0", self.online(f"{RELEASE['commit']}\trefs/tags/v0.2.0\n")["problems"][0]["problem"])

    def test_no_answer_is_said_and_changes_nothing(self):
        result = self.online("", 128)
        self.assertEqual(result["verdict"], "pass")
        self.assertIn("did not answer", result["online"]["error"])


class DeploymentTests(PipelineTest):
    ROLE = "          role-to-assume: ${{ vars.DEPLOY_ROLE }}\n"

    def test_the_example_has_three_deployments(self):
        self.assertEqual([(item["job"], item["environment"], item["signs_in"]) for item in self.check()[1]["deployments"]],
                         [("build", "build", True), ("staging", "staging", True), ("production", "production", True)])

    def test_permanent_keys(self):
        for text in ("${{ secrets.AWS_SECRET_ACCESS_KEY }}", "${{ secrets['PROD_AWS_ACCESS_KEY_ID'] }}", "x ${{ secrets.gcp_sa_key }}", "${{ secrets.SSH_PRIVATE_KEY }}", "${{ secrets.KUBECONFIG_PROD }}"):
            with self.subTest(text):
                self.write(".github/workflows/x.yml", f"on: push\nenv:\n  A: \"{text}\"\njobs: {{}}\n")
                self.assertIn("permanent key", self.problems("CICD-020")[0])
        for text in ("${{ secrets.NPM_TOKEN }}", "${{ secrets.MONKEY }}", "${{ vars.AWS_ACCESS_KEY_ID }}", "${{ steps.a.outputs.AWS_SECRET_ACCESS_KEY }}"):
            with self.subTest(text):
                self.write(".github/workflows/x.yml", f"on: push\nenv:\n  A: \"{text}\"\njobs: {{}}\n")
                self.assertEqual(self.problems("CICD-020"), [])

    def test_a_key_under_another_name(self):
        self.edit(DEPLOY, self.ROLE, self.ROLE + "          aws-secret-access-key: ${{ secrets.TOP }}\n", 2)
        self.assertEqual(len(self.problems("CICD-020")), 2)

    def test_a_job_that_signs_in_needs_an_environment(self):
        self.edit(DEPLOY, "    environment: staging\n", "")
        self.assertIn("names no environment", self.problems("CICD-020")[0])

    def test_sign_in_through_an_action_of_the_project_or_a_command(self):
        action = "runs:\n  using: composite\n  steps:\n    - uses: aws-actions/configure-aws-credentials@" + "a" * 40 + "\n"
        self.write(".github/actions/cloud/action.yml", action)
        for step in ("uses: ./.github/actions/cloud", "uses: $/.github/actions/cloud/", "run: az login --federated-token x"):
            with self.subTest(step):
                self.write(".github/workflows/x.yml", f"on: push\njobs:\n  a:\n    steps:\n      - {step}\n")
                self.assertIn("names no environment", self.problems("CICD-020")[0])

    def test_environments_are_documented(self):
        self.edit(DEPLOY, "    environment: production\n", "    environment:\n      name: live\n      url: https://example.com\n")
        self.assertIn("`live` has no row", self.problems("CICD-020")[0])
        self.edit(files.PIPELINE, "| production | A maintainer, as required reviewer on GitHub |", "| `live` | - |")
        self.assertIn("does not say who approves", self.problems("CICD-020")[0])
        self.edit(files.PIPELINE, "| `live` | - |", "| **live** | A maintainer |")
        self.assertEqual(self.problems("CICD-020"), [])

    def test_a_row_in_a_comment_does_not_count(self):
        self.edit(files.PIPELINE, "| staging | Nobody: only the branch main can use it | A role that can start one SSM document on the staging machine | A finished build |", "<!-- | staging | a | b | c | -->")
        self.assertIn("`staging` has no row", self.problems("CICD-020")[0])

    def test_without_a_deployment(self):
        (self.app / DEPLOY).unlink()
        (self.app / files.PIPELINE).unlink()
        self.assertIn("no job signs in", self.check()[1]["controls"][1]["evidence"])


class ProjectTests(PipelineTest):
    def test_baseline(self):
        self.edit(".sdlc/profile.yaml", "assurance_level: standard", "assurance_level: baseline")
        (self.app / CI).unlink()
        code, result = self.check()
        self.assertEqual((code, {control["status"] for control in result["controls"]}), (0, {"not-applicable"}))

    def test_not_linked_or_broken(self):
        self.edit(".sdlc/profile.yaml", "assurance_level: standard", "assurance_level: none")
        self.assertEqual(self.check()[0], 2)
        (self.app / ".sdlc/profile.yaml").unlink()
        self.assertIn("/sdlc:init", self.check()[1]["error"])


if __name__ == "__main__":
    unittest.main()
