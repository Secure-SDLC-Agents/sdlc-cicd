#!/usr/bin/env bash
# Copy the example pipeline into the current, empty folder and plant the named problems. Used by the eval scaffolds.
# Usage: make_app.sh [problem ...]   (names: see plant.py)
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cp -R "$here/fixtures/good-app/." .
python3 -B "$here/plant.py" "$@"
git init -q -b main
