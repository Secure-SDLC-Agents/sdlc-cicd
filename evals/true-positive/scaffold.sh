#!/usr/bin/env bash
# True positive: 6 problems. A script can find the first 3; the others need a reader.
# Runs with the workspace as the current folder (claude plugin eval --scaffold).
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
"$here/../../scripts/tests/make_app.sh" scan-skips-docs permanent-key production-without-environment \
  role-for-every-branch production-does-not-wait any-image-by-hand
