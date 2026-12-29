#!/usr/bin/env bash
# Start the image IMAGE on the machine INSTANCE through AWS Systems Manager. If it is not healthy, the machine goes back to the image before.
set -euo pipefail
[[ "$IMAGE" =~ ^[a-z0-9./-]+@sha256:[0-9a-f]{64}$ ]] || { echo "IMAGE must have a digest"; exit 1; }
command=$(aws ssm send-command --document-name parcel-tracker-deploy --instance-ids "$INSTANCE" --parameters "image=$IMAGE" --query Command.CommandId --output text)
# `aws ssm wait` gives up after 100 seconds. The new image, the health check and the way back can take longer.
for _ in {1..96}; do
  sleep 5
  status=$(aws ssm get-command-invocation --command-id "$command" --instance-id "$INSTANCE" --query Status --output text)
  case "$status" in
    Success) exit 0 ;;
    Pending | InProgress | Delayed) ;;
    *) echo "The deployment ended with the status $status"; exit 1 ;;
  esac
done
echo "The deployment has no result after 8 minutes"
exit 1
