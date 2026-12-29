"""Plant problems into a copy of the example pipeline. Usage: plant.py [problem ...]   (in the current folder)"""
import sys
from pathlib import Path

CI, DEPLOY, TRUST = ".github/workflows/ci.yml", ".github/workflows/deploy.yml", "infra/trust-production.json"
STAGING, PRODUCTION = "\n  staging:\n", "\n  production:\n"
# problem: [(file, the text after which to look, old text, new text)]
PROBLEMS = {
    # A script can find these
    "scan-skips-docs": [(CI, "", "  pull_request:\n", "  pull_request:\n    paths-ignore: ['docs/**', '**.md']\n")],
    "permanent-key": [(DEPLOY, STAGING, "          role-to-assume: ${{ vars.DEPLOY_ROLE }}\n",
                       "          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}\n          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}\n")],
    "production-without-environment": [(DEPLOY, PRODUCTION, "    environment: production\n", "")],
    # Only a reader can find these
    "role-for-every-branch": [(TRUST, "", '''        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": "repo:example-org/parcel-tracker:environment:production"
        }
''', '''        "StringEquals": { "token.actions.githubusercontent.com:aud": "sts.amazonaws.com" },
        "StringLike": { "token.actions.githubusercontent.com:sub": "repo:example-org/parcel-tracker:*" }
''')],
    "production-does-not-wait": [(DEPLOY, PRODUCTION, "    needs: [build, staging]\n", "    needs: build\n")],
    "any-image-by-hand": [
        (DEPLOY, "", "on:\n  push:\n    branches: [main]\n", "on:\n  push:\n    branches: [main]\n  workflow_dispatch:\n    inputs:\n      image:\n        description: Image to deploy\n        type: string\n"),
        (DEPLOY, PRODUCTION, "          IMAGE: ${{ needs.build.outputs.image }}\n", "          IMAGE: ${{ inputs.image || needs.build.outputs.image }}\n")],
}


def plant(folder: Path, names) -> None:
    for name in names:
        for path, after, old, new in PROBLEMS[name]:
            file = folder / path
            head, mark, tail = file.read_text(encoding="utf-8").partition(after) if after else ("", "", file.read_text(encoding="utf-8"))
            if old not in tail or (after and not mark):
                raise SystemExit(f"{name}: the text to replace is not in {path}")
            file.write_text(head + mark + tail.replace(old, new, 1), encoding="utf-8")


if __name__ == "__main__":
    plant(Path.cwd(), sys.argv[1:])
