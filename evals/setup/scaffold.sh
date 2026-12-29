#!/usr/bin/env bash
# Setup: a linked app without workflows and without a deployment.
# Runs with the workspace as the current folder (claude plugin eval --scaffold).
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
"$here/../../scripts/tests/make_app.sh"
rm -r .github docs infra
