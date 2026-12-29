#!/usr/bin/env bash
# Start the image IMAGE on the machine INSTANCE through AWS Systems Manager. If it is not healthy, the machine goes back to the image before.
set -euo pipefail
[[ "$IMAGE" =~ ^[a-z0-9./-]+@sha256:[0-9a-f]{64}$ ]] || { echo "IMAGE must have a digest"; exit 1; }
command=$(aws ssm send-command --document-name parcel-tracker-deploy --instance-ids "$INSTANCE" --parameters "image=$IMAGE" --query Command.CommandId --output text)
aws ssm wait command-executed --command-id "$command" --instance-id "$INSTANCE"
