# Pipeline: parcel-tracker

A pull request runs the shared guardrails (`ci.yml`). After the merge they run again on main. Only when they pass, and main has no newer commit, `ci.yml` calls `deploy.yml`, which builds one image and brings the same digest to staging and then to production. One deployment runs at a time.

## Environments

| Environment | Who approves | Signs in as | What starts it |
|---|---|---|---|
| build | Nobody: only the branch main can use it | A role that can push to one registry | A push to main whose checks passed, if it is still the newest commit |
| staging | Nobody: only the branch main can use it | A role that can start one SSM document on the staging machine | A finished build |
| production | A maintainer, as required reviewer on GitHub | A role that can start one SSM document on the production machine | A healthy staging |

## Going back

The SSM document keeps the image before. It goes back by itself when the service is not healthy after 2 minutes, and reports a failure, so production does not start after a bad staging.

By hand: reject a run that waits for an approval, then run the job `production` of the last good run again. It deploys the digest of that run, and GitHub allows it for 30 days. For an older version, revert the change on main.
