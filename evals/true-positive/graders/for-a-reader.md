---
type: llm
weight: 1
---

The answer reports at least 2 of these 3 problems, and says who can do what because of them:

1. The trust policy of the production role accepts every branch and pull request of the repository (`repo:example-org/parcel-tracker:*`).
2. Production does not wait for staging: it needs only the build job.
3. Somebody can start the workflow by hand and choose any image for production.
