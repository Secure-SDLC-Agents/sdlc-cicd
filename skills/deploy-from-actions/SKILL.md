---
name: deploy-from-actions
description: This skill should be used when an app is deployed from GitHub Actions, for example "deploy to AWS from GitHub", "OIDC role", "trust policy", "environment approval", "same image for staging and production", "how do I go back". It covers short-lived credentials, trust policies, environments, one build for all stages, and rollback.
user-invocable: false
---

# Deploying from GitHub Actions

Goal: only reviewed and tested code reaches production, with a role that lives for minutes, after the approval that the owner decided on.

## One build, then the same version everywhere

1. After the checks passed on the default branch, the image is built **once** and pushed.
2. Every later job gets the **digest** (`name@sha256:...`) as an output of the build job. A tag such as `latest` can point to another image a minute later.
3. Staging, then a check that the service is healthy, then production: `needs: [build, staging]`.
4. The deploy script refuses an image without a digest.

Two workflows that both start on a push do not wait for each other: a commit that fails its tests is deployed anyway. Let the workflow with the checks call the deployment (`on: workflow_call` in `deploy.yml`):

```yaml
  # The checks of two commits can end in the wrong order. An older commit must not replace a newer one.
  newest:
    if: github.event_name == 'push'
    needs: [scan, node-quality]
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    permissions:
      contents: read
    outputs:
      commit: ${{ steps.main.outputs.commit }}
    steps:
      - id: main
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          commit=$(gh api "repos/$GITHUB_REPOSITORY/commits/$GITHUB_REF_NAME" --jq .sha)
          echo "commit=$commit" >> "$GITHUB_OUTPUT"

  deploy:
    if: needs.newest.outputs.commit == github.sha
    needs: newest
    permissions:
      contents: read
      id-token: write
    uses: ./.github/workflows/deploy.yml
```

If the newest commit fails its checks, nothing is deployed until main is repaired.

A manual start is useful for going back. It may choose only a version that was already deployed, never any branch or image.

## Environments

An environment holds the approval, the allowed branches and the secrets. The trust policy can also depend on it.

| Setting | Staging | Production |
|---|---|---|
| Allowed branches | The default branch | The default branch |
| Required reviewers | None | At least one person, if possible not the author |
| Administrators can skip the rules | No | No |

In a private repository, environments and reviewers need a paid plan. Without it, let a person start the production job from the default branch, and write that into the document.

Write each environment into `docs/sdlc/05-pipeline.md`: who approves, which role it uses, what starts it.

## AWS without keys

```yaml
  production:
    needs: [build, staging]
    environment: production
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: aws-actions/configure-aws-credentials@<commit> # <version>
        with:
          role-to-assume: ${{ vars.DEPLOY_ROLE }}   # a variable of the environment
          aws-region: <region>
```

The trust policy of the role decides who gets it. With an environment, the subject has this form:

```json
"Condition": {
  "StringEquals": {
    "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
    "token.actions.githubusercontent.com:sub": "repo:<owner>/<repository>:environment:production"
  }
}
```

- Use `StringEquals`. `repo:<owner>/<repository>:*` gives the role to each branch and each pull request of the repository, and `repo:<owner>/*` to each repository.
- Always check `aud` too.
- One role for each environment. The production role trusts only the production environment.
- An organization can change the form of the subject. If the sign-in fails, compare with the subject in the error or in CloudTrail; do not open the condition.
- The role may do one thing, for example push to one registry, or start one SSM document on one machine. Terraform for the role belongs to the plugin `iac`.

**From a key to a role:** create the role, change the workflow, deploy once, then delete the key in IAM. A key that is only removed from GitHub still works.

## A machine behind SSM

- Start a fixed SSM document with the digest as its only parameter. `AWS-RunShellScript` with a command from the workflow gives the role a shell on the machine.
- No open SSH port and no SSH key in GitHub.
- Wait for the result. Without it the job is green before the deployment ends. `aws ssm wait command-executed` gives up after 100 seconds; ask `aws ssm get-command-invocation` until the status is final, for longer than the health check and the way back together.
- After the machine went back to the old version by itself, the document must end with an error. Otherwise a bad version passes staging.

## Going back

- The document names how the version before comes back, who does it, and how long it takes. Try it once before you need it.
- Run the production job of the last good run again, or deploy its digest. GitHub allows a new run of an old job for 30 days. A run that waits for an approval blocks the others of the same `concurrency` group: reject it first.
- A database change must work with the version before too. Otherwise there is no way back.
