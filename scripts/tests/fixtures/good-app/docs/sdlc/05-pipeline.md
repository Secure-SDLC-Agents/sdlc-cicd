# Pipeline: parcel-tracker

A pull request runs the shared guardrails (`ci.yml`). After the merge, `deploy.yml` builds one image and brings the same digest to staging and then to production.

## Environments

| Environment | Who approves | Signs in as | What starts it |
|---|---|---|---|
| build | Nobody: only the branch main can use it | A role that can push to one registry | A push to main |
| staging | Nobody: only the branch main can use it | A role that can start one SSM document on the staging machine | A finished build |
| production | A maintainer, as required reviewer on GitHub | A role that can start one SSM document on the production machine | A healthy staging |

## Going back

The SSM document keeps the image before. It goes back by itself when the service is not healthy after 2 minutes. By hand: run the job `production` of the last good run again. It deploys the digest of that run.
