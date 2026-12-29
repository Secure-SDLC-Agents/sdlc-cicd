---
name: actions-hardening
description: This skill should be used when writing, reviewing or fixing a GitHub Actions workflow, for example "is this workflow safe", "pull_request_target", "permissions", "pin actions", "script injection", "cache in a release job". It covers triggers, untrusted input, permissions, pins, secrets, caches and checks that cannot be skipped.
user-invocable: false
---

# Hardening GitHub Actions

Ask three questions about each job: whose code runs here, what can its token and secrets do, and who can start it?

## Triggers

| Trigger | Whose code | Token and secrets | Rule |
|---|---|---|---|
| `pull_request` | The pull request | From a fork: read only, no secrets | The normal place for checks |
| `pull_request_target`, `issue_comment` | The default branch | Can write, has secrets, also for forks | Never check out or run code of the pull request |
| `workflow_run` | The default branch | Can write, has secrets | Files from the other run are untrusted: check their type and content |
| `workflow_dispatch` | The branch that somebody chooses | Can write, has secrets | Everybody with write access can start it. Treat each input as untrusted |
| `push` to the default branch | Reviewed code, if the branch is protected | Can write, has secrets | The normal place for a build and a deployment |

## Untrusted input

A title, a branch name, a comment, a commit message and a file name come from other people. `${{ }}` puts them into the script **before** the shell starts:

```yaml
# wrong: a title such as "; curl ... | sh" runs
- run: echo "${{ github.event.pull_request.title }}"

# right: the shell gets a variable
- env:
    TITLE: ${{ github.event.pull_request.title }}
  run: echo "$TITLE"
```

The same is true for `actions/github-script`, and for outputs of a job that read such a text.

## Permissions

- `permissions: {}` at the top, then only what each job needs.
- A job that runs code of the app, such as tests or a build, gets `contents: read` and no more. Put a step that needs more into a job of its own.
- `persist-credentials: false` on each checkout that does not push.
- `id-token: write` only in the job that signs in.

## Pins

- Pin each action and each called workflow to a full commit, with the version as a comment, so that Dependabot or Renovate can update it.
- A commit of a fork also works under the name of the original repository. Compare the commit with the tag of the release: `cicd-check --online` does that for the guardrails.
- Pin container images by digest, and tools by version.
- For an action of the same repository, `$/path` always means the commit that runs. `./path` means whatever lies in the folder at that moment, so an earlier step can replace it. actionlint 1.7.12 refuses `$/`; until the guardrails have a version that knows it, use `./` after a checkout of the same commit.

## Secrets

- No permanent key for a cloud: use OIDC (`deploy-from-actions`).
- Keep the other secrets in an environment, not in the repository. Then only a job with that environment gets them.
- Never `secrets: inherit` for a workflow of another repository. Name each secret.
- A masked secret can still leak when it is changed, for example encoded or cut.

## Caches and files between jobs

- A job on the default branch can restore a cache that another job on that branch wrote. A job that builds a release restores no cache.
- `upload-artifact` with a whole folder can contain `.git/config` or `.env`. Name the files.

## Checks that cannot be skipped

- GitHub counts a job that its `if` skips as **passed**. A job is also skipped when a job in its `needs` fails.
- With a filter for paths the check never reports. If it is required, the pull request waits forever; if not, nobody notices.
- To run a job only for some changes, start it always and decide inside, in a step.
- A required check protects only when the branch rules also apply to administrators.

## Other habits

- `timeout-minutes` on each job. `concurrency` for deployments, without `cancel-in-progress`.
- For checks, cancel only old runs of the same pull request. A group with `github.ref` also cancels the checks of the commit before on the default branch. Use `github.event.pull_request.number || github.sha`.
- No runner of your own for a public repository: a pull request could run code on it.
- `continue-on-error` on a security check makes it a decoration.
