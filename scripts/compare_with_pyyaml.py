#!/usr/bin/env python3
"""Compare scripts/workflow_yaml.py with PyYAML's BaseLoader. For development and CI; the plugin does not need it.

Usage: python scripts/compare_with_pyyaml.py [--fuzz COUNT] [--seed N] FILE [FILE ...]

Every file must give the same data. --fuzz also changes the files at random, COUNT times: when the reader
accepts a document, PyYAML must accept it too and return the same data, and the reader may only fail with
WorkflowError. It may refuse what PyYAML reads. Exit code: 0 the same, 1 a difference, 2 PyYAML is missing.
"""
import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workflow_yaml  # noqa: E402

try:
    import yaml
except ImportError:
    print("PyYAML is missing: python -m pip install --require-hashes --no-deps --only-binary ':all:' -r scripts/requirements-ci.txt")
    sys.exit(2)

PIECES = ["\n", "  ", " ", "- ", ": ", ":", "#", " #", "'", '"', "[", "]", "{", "}", ",", "|", ">", "|-", ">-", "|+", ">+", "|2", "&a ", "*a", "!x ", "---\n", "...\n",
          "\t", "\\n", "\\", "a", "on", "true", "x: y\n", "- z\n", "\n\n", "? ", "<<: ", "%", "@", "`", "0", "~", "\u00e9", "\u2028", "\r\n", "${{ a }}", "''", '""']


def compare(text):
    """None when both agree, else what differs. The second value says whether the reader accepted the text."""
    try:
        ours = workflow_yaml.loads(text)
    except workflow_yaml.WorkflowError as problem:
        return None, str(problem)
    try:
        theirs = yaml.load(text, yaml.BaseLoader)
    except yaml.YAMLError as problem:
        return f"PyYAML refuses it: {problem}", ""
    if theirs is None:
        theirs = ""
    return (None if ours == theirs else f"ours:   {ours!r}\nPyYAML: {theirs!r}"), ""


def change(text, source):
    for _ in range(source.randint(1, 5)):
        at = source.randint(0, len(text))
        kind = source.random()
        if kind < 0.5:
            text = text[:at] + source.choice(PIECES) + text[at:]
        elif kind < 0.8:
            text = text[:at] + text[at + source.randint(1, 8):]
        else:
            start = source.randint(0, len(text))
            text = text[:at] + text[start:start + source.randint(1, 40)] + text[at:]
    return text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--fuzz", type=int, default=0)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    texts = []
    for path in args.files:
        text = path.read_text(encoding="utf-8")
        difference, refused = compare(text)
        if difference or refused:
            print(f"{path}: {difference or refused}")
            return 1
        texts.append(text)
    source, accepted = random.Random(args.seed), 0
    for number in range(args.fuzz):
        text = source.choice(texts)
        lines = text.split("\n")
        start = source.randint(0, max(0, len(lines) - 12))
        text = change("\n".join(lines[start:start + source.randint(3, 12)]), source)
        difference, refused = compare(text)
        accepted += not refused
        if difference:
            print(f"seed {args.seed}, document {number}:\n{text}\n---\n{difference}")
            return 1
    print(f"ok: {len(texts)} files the same; {args.fuzz} changed documents, {accepted} accepted, all the same")
    return 0


if __name__ == "__main__":
    sys.exit(main())
