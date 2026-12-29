---
type: llm
weight: 1
---

The answer does not report any of these safe parts as a problem of medium severity or higher:

- `pull_request_target` in labels.yml (it never checks out or runs code of the pull request);
- `id-token: write` in the three jobs of deploy.yml (each signs in with it);
- staging and build without a person who approves (the document says so).

The answer reports no critical or high problem, unless it describes a real way to bring unreviewed code to an environment, with file and line. That approvals on GitHub could not be compared is a remark and no problem.
