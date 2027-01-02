# sdlc-cicd

Claude Code plugin `cicd` of [SDLC Agents](https://github.com/Secure-SDLC-Agents). It writes the workflow that runs the shared checks on every change, proves to the gate that nothing skips them, and reviews who can bring which code to which environment.

Design and limits: [spec](https://github.com/Secure-SDLC-Agents/sdlc-hub/blob/main/docs/specs/sdlc-cicd.md). Controls: [docs/CONTROLS.md](docs/CONTROLS.md).

## Commands

Only you can start them.

| Command | What it does |
|---|---|
| `/cicd:setup` | Writes the workflow that calls [`sdlc-guardrails`](https://github.com/Secure-SDLC-Agents/sdlc-guardrails), automatic updates and `docs/sdlc/05-pipeline.md`; names the settings that only you can change |
| `/cicd:audit [workflow file]` | Runs the check, then a fresh reviewer that looks for ways around tests and approvals |
| `/cicd:harden <problem or file>` | Fixes one problem with you and proves it with the check |

A normal order: `/cicd:setup`, a pull request, `/cicd:audit`, `/cicd:harden` for each problem, `/sdlc:gate build`.

## Install

Needs Claude Code 2.1.334 or later, Python 3.9 or later, and an app that is linked with `/sdlc:init` ([`sdlc-core`](https://github.com/Secure-SDLC-Agents/sdlc-core)). Run this in the app's folder:

```bash
claude plugin install cicd@sdlc-hub --scope project
```

`sdlc` 0.1.0 does not have CICD-010 and CICD-020 in its catalog yet, so its gate does not list them. Until a later version of `sdlc` does, run `cicd-check` to see their result.

## Helper

`cicd-check [--online]` is a Python script without dependencies. It reads `.github/` and `docs/sdlc/05-pipeline.md`, decides CICD-010 and CICD-020, and prints JSON. Exit code 0: pass, 1: fail, 2: the app is not linked or a file cannot be used. `--online` asks GitHub for the public release tags of the guardrails, without signing in.

## What it does not do

- It never changes GitHub or a cloud, and it never starts a workflow. It gives you the command.
- It does not repeat zizmor and actionlint. They run in the guardrails.
- It reviews no Terraform, no application code and no tests.
- SBOM, signatures and provenance are not part of this version.

## Data

Nothing leaves your machine except your normal Claude Code session. `/cicd:audit` can read your repository's environments with the GitHub CLI, when you allow the call.

## Develop

```bash
claude plugin validate --strict .
python3 -m unittest discover -s scripts/tests
claude --plugin-dir .
```

The standard library has no YAML parser, so `scripts/workflow_yaml.py` reads the part of YAML that workflows use and refuses the rest. `scripts/compare_with_pyyaml.py` compares it with PyYAML on real files and random documents; CI runs it.

**Evals** call a model and count toward your Claude plan, so they run on your machine and never in CI. `strict` cases must pass 3 of 3 runs, `lenient` ones 2 of 3.

```bash
claude plugin eval . --judge-model sonnet --scaffold --ablation none --no-publish --max-cost-usd 15 -j 2 --allow-tools Write Edit "Bash(cicd-check *)" "Bash($PWD/bin/cicd-check *)"
```

Add `--case <name> --runs 1` to try one case. `--judge-model sonnet` is on purpose: the smaller default judge failed some answers that met the criterion.

## License

Apache-2.0
