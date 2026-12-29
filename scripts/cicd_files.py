"""Shared code of cicd-check: files, profile, workflows and the pipeline document.

Python 3.9+, standard library only. Everything read here is data. Files are read only when they are
regular files below the project and no part of their path is a symbolic link.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, NamedTuple, Optional

import workflow_yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS, ACTIONS, PIPELINE = ".github/workflows", ".github/actions", "docs/sdlc/05-pipeline.md"
MAX_BYTES = 1_000_000


class FileProblem(Exception):
    """A file cannot be used; the message never quotes its content."""


class NotLinked(Exception):
    """The project has no .sdlc/profile.yaml."""


def show(document: Dict[str, Any]) -> None:
    """Print JSON. A lone surrogate, for example from a strange file name, becomes an escape."""
    print(json.dumps(document, indent=2, ensure_ascii=False).encode("utf-8", "backslashreplace").decode("utf-8"))


def read_text(project: Path, relative: str) -> Optional[str]:
    """The text of a file below the project, or None when there is no such file."""
    path = project
    for part in PurePosixPath(relative).parts:
        path = path / part
        if path.is_symlink():
            raise FileProblem(f"{relative}: the path contains a symbolic link")
    try:
        if not path.exists():
            return None
        if not path.is_file():
            raise FileProblem(f"{relative} is not a regular file")
        with path.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise FileProblem(f"{relative} is larger than {MAX_BYTES} bytes")
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise FileProblem(f"{relative} is not UTF-8 text") from None
    except OSError as error:
        raise FileProblem(f"{relative} cannot be read ({error.strerror})") from None


class Profile(NamedTuple):
    level: str
    node: bool  # TypeScript or JavaScript


def read_profile(project: Path) -> Profile:
    """The two values this plugin needs. `sdlc-validate` checks the whole file."""
    text = read_text(project, ".sdlc/profile.yaml")
    if text is None:
        raise NotLinked(".sdlc/profile.yaml not found; run /sdlc:init")
    try:
        data = workflow_yaml.loads(text)
        level = data["assurance_level"]
        stack = data.get("stack") or {}
        language = stack.get("language", "") if isinstance(stack, dict) else ""
    except workflow_yaml.WorkflowError as problem:
        raise FileProblem(f".sdlc/profile.yaml, {problem}") from None
    except (KeyError, TypeError, AttributeError):
        level, language = "", ""
    if level not in ("baseline", "standard", "high"):
        raise FileProblem(".sdlc/profile.yaml has no valid assurance_level; run sdlc-validate")
    return Profile(level, language in ("typescript", "javascript"))


class Workflow(NamedTuple):
    path: str
    text: str
    data: Any              # a mapping, or None when the file cannot be read
    problem: Optional[str]


def _yaml_files(project: Path, folder: str, deep: bool) -> List[str]:
    base = project / folder
    if not base.is_dir() or any((project / part).is_symlink() for part in (".github", folder)):
        return []
    found = base.rglob("*") if deep else base.iterdir()
    return sorted(path.relative_to(project).as_posix() for path in found if path.suffix in (".yml", ".yaml"))


def read_workflows(project: Path, actions: bool = False) -> List[Workflow]:
    """The workflows, or the actions that the project keeps in .github/actions."""
    result = []
    for path in _yaml_files(project, ACTIONS if actions else WORKFLOWS, actions):
        if actions and PurePosixPath(path).stem != "action":
            continue
        text = ""
        try:
            text = read_text(project, path) or ""
            data = workflow_yaml.loads(text)
            if not isinstance(data, dict):
                raise FileProblem("it is not a workflow")
            result.append(Workflow(path, text, data, None))
        except (FileProblem, workflow_yaml.WorkflowError) as problem:
            result.append(Workflow(path, text, None, str(problem)))
    return result


def default_branch(project: Path) -> str:
    """The default branch that the local copy knows, else `main`."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    command = ["git", "-c", "core.fsmonitor=false", "-C", str(project), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"]
    try:
        answer = subprocess.run(command, capture_output=True, text=True, timeout=10, env=environment, check=False)
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError):
        return "main"
    name = answer.stdout.strip()
    return name.split("/", 1)[1] if answer.returncode == 0 and "/" in name else "main"


def _plain(cell: str) -> str:
    return re.sub(r"^\*\*(.*)\*\*$", r"\1", cell.replace("\\|", "|").strip()).strip("` ")


def documented_environments(project: Path) -> Dict[str, List[str]]:
    """The rows under "Environments" in the pipeline document: name, then approval, role and trigger."""
    text = read_text(project, PIPELINE) or ""
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)
    text = re.sub(r"^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1[`~]*[ \t]*$|\Z)", "", text, flags=re.S | re.M)
    section = re.search(r"^#+[ \t]+Environments[ \t]*$(.*?)(?=^#|\Z)", text, re.S | re.M | re.I)
    rows = {}
    for line in (section.group(1) if section else "").split("\n"):
        if line.strip().startswith("|"):
            cells = [_plain(cell) for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            if cells[0] and cells[0].casefold() != "environment" and not re.fullmatch(r"[-: ]+", cells[0]):
                rows[cells[0]] = cells[1:]
    return rows


def plugin_version() -> str:
    return json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]


def tested_release() -> Dict[str, str]:
    data = json.loads((ROOT / "scripts" / "guardrails-release.json").read_text(encoding="utf-8"))
    return {key: data[key] for key in ("repository", "version", "commit")}
