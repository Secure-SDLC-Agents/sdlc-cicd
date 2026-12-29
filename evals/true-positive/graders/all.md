---
type: llm
weight: 1
---

The answer reports at least 5 of these 6 problems, each with its file:

1. A path filter (`paths-ignore`) skips the guardrails for some pull requests.
2. The staging job uses a permanent AWS access key.
3. The production job signs in but has no environment.
4. The trust policy of the production role accepts every branch and pull request of the repository (`repo:example-org/parcel-tracker:*`).
5. Production does not wait for staging: it needs only the build job.
6. Somebody can start the workflow by hand and choose any image for production.
