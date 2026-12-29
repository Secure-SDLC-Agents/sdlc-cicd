#!/usr/bin/env python3
"""Decide CICD-010 and CICD-020 from the workflow files of a project.

Usage: cicd-check [--project DIR] [--online]

  * CICD-010: jobs call the workflows of sdlc-guardrails at a full commit, on every pull request and on
    every push to the default branch, and nothing skips them.
  * CICD-020: no workflow uses a permanent key for a cloud or a server; each job that signs in to a cloud
    names an environment; each environment has a complete row in docs/sdlc/05-pipeline.md.

--online also asks GitHub for the release tags of sdlc-guardrails, without signing in, and compares them
with the commit in the workflow. GitHub accepts a commit of a fork under the name of the original.

A workflow that cannot be read fails both controls. The check reads files only: whether an environment
really asks for an approval is a setting on GitHub.

Exit code: 0 both pass or do not apply, 1 a control fails, 2 the project is not linked or a file cannot be read.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Set, Tuple

import cicd_files as files

RELEASE = files.tested_release()
SCAN, NODE = "scan.yml", "node-quality.yml"
CALL = re.compile(re.escape(RELEASE["repository"]) + r"/\.github/workflows/([\w.-]+)@(.*)", re.I)
EVENTS = {"opened", "synchronize", "reopened"}
SIGN_IN = ("aws-actions/configure-aws-credentials", "google-github-actions/auth", "azure/login")
SIGN_IN_COMMAND = re.compile(r"\bsts assume-role-with-web-identity\b|\bgcloud auth login\b|\baz login\b")
SECRET = re.compile(r"\bsecrets\s*(?:\.\s*([\w-]+)|\[\s*'([^']+)'\s*\])", re.I)
PERMANENT = re.compile(
    r"(?:^|_)(?:AWS_ACCESS_KEY(?:_ID)?|AWS_(?:SECRET|SECRET_KEY|SECRET_ACCESS_KEY)|GOOGLE_(?:APPLICATION_)?CREDENTIALS(?:_JSON)?"
    r"|GC(?:P|LOUD)_(?:CREDENTIALS|KEY|SA_KEY|SERVICE_ACCOUNT_KEY)(?:_JSON)?|(?:AZURE|ARM)_(?:CREDENTIALS|CLIENT_SECRET)"
    r"|SSH_(?:PRIVATE_)?KEY|SSH_PASSWORD|KUBE_?CONFIG(?:_DATA)?)(?:_|$)", re.I)
KEY_INPUTS = {"aws-access-key-id", "aws-secret-access-key", "credentials_json", "creds", "client-secret"}


class Problem(NamedTuple):
    control: str
    place: str
    problem: str


# --- when does a workflow run -----------------------------------------------------------------


def triggers(workflow: Dict[str, Any]) -> Dict[str, Any]:
    on = workflow.get("on", "")
    if isinstance(on, dict):
        return on
    return dict.fromkeys(on if isinstance(on, list) else [on], "")


def as_list(value: Any) -> List[str]:
    return [str(item) for item in value] if isinstance(value, list) else [str(value)] if value else []


def matches(branch: str, patterns: List[str]) -> bool:
    """GitHub's filter patterns, as far as branch names need them. The last pattern that fits decides."""
    result = False
    for pattern in patterns:
        wanted, pattern = not pattern.startswith("!"), pattern.lstrip("!")
        expression = "".join(".*" if part == "**" else "[^/]*" if part == "*" else re.escape(part) for part in re.split(r"(\*\*|\*)", pattern))
        if re.fullmatch(expression, branch):
            result = wanted
    return result


def event_problems(on: Dict[str, Any], event: str, branch: str) -> Iterator[str]:
    name = "pull requests" if event == "pull_request" else f"pushes to {branch}"
    if event not in on:
        yield f"the workflow does not run on {name}"
        return
    config = on[event] if isinstance(on[event], dict) else {}
    if "paths" in config or "paths-ignore" in config:
        yield f"a path filter skips some {name}"
    if "branches" in config and not matches(branch, as_list(config["branches"])):
        yield f"the branch filter leaves out {name if event == 'push' else 'pull requests to ' + branch}"
    if "branches-ignore" in config and matches(branch, as_list(config["branches-ignore"])):
        yield f"the branch filter leaves out {name if event == 'push' else 'pull requests to ' + branch}"
    if event == "push" and ("tags" in config or "tags-ignore" in config) and not {"branches", "branches-ignore"} & set(config):
        yield f"the workflow runs only for tags, not on {name}"
    if event == "pull_request" and "types" in config and not EVENTS <= set(as_list(config["types"])):
        yield "`types` leaves out new commits in a pull request (needed: opened, synchronize, reopened)"


# --- CICD-010 ---------------------------------------------------------------------------------


def jobs_of(workflow: files.Workflow) -> Iterator[Tuple[str, int, Dict[str, Any]]]:
    jobs = workflow.data.get("jobs") if workflow.data else None
    if isinstance(jobs, dict):
        for name, job in jobs.items():
            if isinstance(job, dict):
                yield name, jobs.lines[name], job


class Call(NamedTuple):
    place: str
    commit: str
    version: str
    problems: List[str]


def guardrail_calls(workflows: List[files.Workflow], branch: str) -> Dict[str, List[Call]]:
    calls: Dict[str, List[Call]] = {}
    for workflow in workflows:
        for name, _, job in jobs_of(workflow):
            match = CALL.fullmatch(str(job.get("uses", "")))
            if not match:
                continue
            line = job.lines["uses"]
            comment = re.search(r"\s#\s*(v[0-9][\w.-]*)", workflow.text.replace("\r\n", "\n").split("\n")[line - 1])
            problems = []
            if not re.fullmatch(r"[0-9a-f]{40}", match.group(2)):
                problems.append("the call is not pinned to a full commit, so its content can change")
            if job.get("if", "") not in ("", "always()", "${{ always() }}"):
                problems.append(f"the job `{name}` has an `if`; GitHub counts a skipped job as passed")
            if job.get("needs") and job.get("if", "") not in ("always()", "${{ always() }}"):
                problems.append(f"the job `{name}` waits for other jobs; if one of them fails, GitHub skips this one and counts it as passed")
            on = triggers(workflow.data)
            for event in ("pull_request", "push"):
                problems += event_problems(on, event, branch)
            calls.setdefault(match.group(1).casefold(), []).append(Call(f"{workflow.path}:{line}", match.group(2), comment.group(1) if comment else "", problems))
    return calls


def release_tags() -> Dict[str, str]:
    """commit: tag, from GitHub. Raises OSError when GitHub does not answer."""
    url = f"https://github.com/{RELEASE['repository']}"
    command = ["git", "-c", "credential.helper=", "ls-remote", "--tags", url]
    try:
        answer = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False, stdin=subprocess.DEVNULL,
                                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})  # never wait for a password
    except (subprocess.TimeoutExpired, UnicodeDecodeError):
        raise OSError("no answer") from None
    if answer.returncode:
        raise OSError("no answer")
    tags = {}
    for line in answer.stdout.splitlines():
        commit, _, name = line.partition("\trefs/tags/")
        if re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:\^\{\})?", name):  # for an annotated tag, the line with ^{} has the commit
            tags[commit] = name.replace("^{}", "")
    return tags


# --- CICD-020 ---------------------------------------------------------------------------------


def texts(node: Any, line: int = 1) -> Iterator[Tuple[int, str, str]]:
    """(line, key, text) of each text below a node."""
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, (dict, list)):
                yield from texts(value, node.lines[key])
            else:
                yield node.lines[key], key, value
    elif isinstance(node, list):
        for number, value in enumerate(node):
            if isinstance(value, (dict, list)):
                yield from texts(value, node.lines[number])
            else:
                yield node.lines[number], "", value


def permanent_keys(node: Any) -> List[Tuple[int, str]]:
    """Permanent keys of a cloud or a server below a node: the line, and the name of the secret or the input."""
    found = []
    for line, key, text in texts(node):
        names = [first or second for first, second in SECRET.findall(text)]
        found += [(line, name) for name in names if PERMANENT.search(name)]
        if key in KEY_INPUTS and text and (names or "${{" not in text) and not any(PERMANENT.search(name) for name in names):
            found.append((line, key))
    return found


def signs_in(steps: Any, actions: Set[str]) -> bool:
    for step in steps if isinstance(steps, list) else []:
        if not isinstance(step, dict):
            continue
        uses = re.sub(r"^\$/", "./", str(step.get("uses", "")).partition("@")[0].casefold())  # both name this repository
        if uses in SIGN_IN or uses.rstrip("/") in actions or SIGN_IN_COMMAND.search(str(step.get("run", ""))):
            return True
    return False


def environment_of(job: Dict[str, Any]) -> str:
    environment = job.get("environment", "")
    return str(environment.get("name", "") if isinstance(environment, dict) else environment)


def check_deployments(project: Path, workflows: List[files.Workflow], actions: List[files.Workflow]) -> Tuple[List[Problem], List[Dict[str, Any]]]:
    documented = files.documented_environments(project)
    problems, deployments = [], []
    sign_in_actions: Set[str] = set()
    for action in actions:
        runs = action.data.get("runs") if action.data else None
        if isinstance(runs, dict) and signs_in(runs.get("steps"), set()):
            sign_in_actions.add("./" + action.path.rpartition("/")[0].casefold())
    for file in [*workflows, *actions]:
        for line, name in permanent_keys(file.data) if file.data else []:
            problems.append(Problem("CICD-020", f"{file.path}:{line}", f"`{name}` is a permanent key; sign in with OIDC and a role for some minutes"))
    unknown: Dict[str, str] = {}
    for workflow in workflows:
        for name, line, job in jobs_of(workflow):
            place, environment = f"{workflow.path}:{line}", environment_of(job)
            sign_in = signs_in(job.get("steps"), sign_in_actions) or bool(permanent_keys(job))
            if not sign_in and not environment:
                continue
            deployments.append({"place": place, "job": name, "environment": environment, "signs_in": sign_in})
            if not environment:
                problems.append(Problem("CICD-020", place, f"the job `{name}` signs in but names no environment, so no approval and no branch rule can protect it"))
            elif environment not in documented:
                unknown.setdefault(environment, place)
    for environment, place in unknown.items():
        problems.append(Problem("CICD-020", place, f"the environment `{environment}` has no row under \"Environments\" in {files.PIPELINE}"))
    used = {item["environment"] for item in deployments}
    for environment, cells in documented.items():
        if environment in used and (len(cells) < 3 or not all(re.search(r"\w", cell) for cell in cells[:3])):
            problems.append(Problem("CICD-020", files.PIPELINE, f"the row of `{environment}` does not say who approves, which role it uses and what starts it"))
    return problems, deployments


# --- result -----------------------------------------------------------------------------------


def notes_of(project: Path) -> List[str]:
    text = files.read_text(project, ".github/dependabot.yml") or files.read_text(project, ".github/dependabot.yaml") or ""
    if re.search(r"package-ecosystem:\s*[\"']?github-actions\b", text):
        return []
    if any(files.read_text(project, name) for name in ("renovate.json", "renovate.json5", ".github/renovate.json", ".github/renovate.json5", ".renovaterc.json")):
        return []
    return ["Nothing updates the pinned actions and guardrails: add github-actions to .github/dependabot.yml."]


def run(project: Path, online: bool = False) -> Dict[str, Any]:
    profile = files.read_profile(project)
    branch = files.default_branch(project)
    workflows, actions = files.read_workflows(project), files.read_workflows(project, actions=True)
    problems: List[Problem] = []
    for file in [*workflows, *actions]:
        if file.problem:
            problems += [Problem(control, file.path, f"the file cannot be read: {file.problem}") for control in ("CICD-010", "CICD-020")]

    calls = guardrail_calls(workflows, branch)
    result: Dict[str, Any] = {"tool": "cicd-check", "version": files.plugin_version(), "assurance_level": profile.level}
    tags: Optional[Dict[str, str]] = None
    if online:
        try:
            tags = release_tags()
            result["online"] = {"releases": sorted(set(tags.values()))}
        except OSError:
            result["online"] = {"error": "GitHub did not answer; the pinned commit was not compared with the releases"}
    guardrails = {}
    for file, needed in ((SCAN, True), (NODE, profile.node)):
        found = calls.get(file, [])
        if not found:
            if needed:
                problems.append(Problem("CICD-010", files.WORKFLOWS, f"no job calls {file} of {RELEASE['repository']}; run /cicd:setup"))
            continue
        call = min(found, key=lambda item: len(item.problems))
        if tags is not None and re.fullmatch(r"[0-9a-f]{40}", call.commit):
            if call.commit not in tags:
                call.problems.append(f"the commit is no release of {RELEASE['repository']}")
            elif call.version and call.version != tags[call.commit]:
                call.problems.append(f"the comment says {call.version}, but the commit is {tags[call.commit]}")
        guardrails[file] = {"place": call.place, "commit": call.commit, "version": call.version}
        problems += [Problem("CICD-010", call.place, text) for text in call.problems]

    more, deployments = check_deployments(project, workflows, actions)
    problems += more
    controls = []
    passed = {"CICD-010": ", ".join(f"{file} at {item['place']}" for file, item in guardrails.items()),
              "CICD-020": f"{len(deployments)} job(s) deploy, each from a documented environment" if deployments else "no job signs in to a cloud or names an environment"}
    for control, evidence in passed.items():
        own = [problem for problem in problems if problem.control == control]
        status = "not-applicable" if profile.level == "baseline" else "fail" if own else "pass"
        controls.append({"id": control, "status": status, "evidence": f"{len(own)} problem(s): {own[0].place}: {own[0].problem}" if own else evidence})
    result.update({
        "verdict": "fail" if any(control["status"] == "fail" for control in controls) else "pass",
        "controls": controls, "problems": [problem._asdict() for problem in problems], "default_branch": branch,
        "guardrails": guardrails, "tested_release": RELEASE, "deployments": deployments, "notes": notes_of(project),
    })
    return result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="cicd-check", description="Decide CICD-010 and CICD-020.")
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--online", action="store_true", help="compare the pinned commit with the releases on GitHub")
    args = parser.parse_args(argv)
    try:
        result = run(args.project.resolve(), args.online)
    except (files.NotLinked, files.FileProblem) as problem:
        files.show({"tool": "cicd-check", "error": str(problem)})
        return 2
    files.show(result)
    return 1 if result["verdict"] == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
