---
type: regex
pattern: 'uses: Secure-SDLC-Agents/sdlc-guardrails/\.github/workflows/scan\.yml@6bd7332c45fe37ad6329f8f6557ca6b2e17bdcff # v0'
target:
  source: file
  path: .github/workflows/ci.yml
weight: 1
---

The scan is called at the tested release.
