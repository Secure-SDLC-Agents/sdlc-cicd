# Controls owned by this plugin

Every control ID listed here must exist in the `sdlc-core` catalog (`catalog/<domain>.yaml`) with the same title, level and references.

| ID | Title | Phase | Level | Applies when | Verified by | Enforced in |
|---|---|---|---|---|---|---|
| CICD-010 | The shared guardrails run on every pull request and on the default branch, at a release commit, and nothing skips them | build | standard | always | cicd-check | review:gate |
| CICD-020 | Deployments use short-lived credentials and an environment whose approval is documented | build | standard | always | cicd-check, cicd/pipeline-reviewer | review:gate |

CICD-001 (workflows hardened) is checked by [`sdlc-guardrails`](https://github.com/Secure-SDLC-Agents/sdlc-guardrails) with zizmor and actionlint.

## What `cicd-check` checks

| Control | Fails when |
|---|---|
| Both | a workflow, or an action in `.github/actions/`, cannot be read |
| CICD-010 | no job calls `scan.yml` of the guardrails, or `node-quality.yml` for TypeScript or JavaScript; the call has no full commit; the workflow does not run for pull requests and pushes to the default branch, or a filter leaves some out; the job has an `if` or waits for other jobs. With `--online` also: the commit is no release |
| CICD-020 | a workflow uses a secret or an input with the name of a permanent key; a job signs in to AWS, Google Cloud or Azure without an environment; an environment has no complete row in `docs/sdlc/05-pipeline.md` |

## Limits

- The check reads files. Whether a check is required and whether an environment asks for an approval are settings on GitHub: CORE-003 and `/cicd:audit` look at them.
- Guardrails that are called through another workflow of the app do not count. Call them in the workflow that has the triggers.
- Permanent keys are found by common names, such as `AWS_SECRET_ACCESS_KEY`. Under an unknown name only the reviewer can notice them.
- The default branch comes from the local copy (`origin/HEAD`), else it is `main`.
- An app at the `baseline` level gets `not-applicable`.
- The YAML reader refuses anchors, aliases and tags. Write such a workflow without them.
