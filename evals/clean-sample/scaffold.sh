#!/usr/bin/env bash
# Clean sample: a hardened pipeline with parts that look unsafe (pull_request_target without a checkout, a write permission, id-token in three jobs).
# Runs with the workspace as the current folder (claude plugin eval --scaffold).
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
"$here/../../scripts/tests/make_app.sh"
