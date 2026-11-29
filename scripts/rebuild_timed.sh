#!/usr/bin/env bash
# Build the whole AWS side from nothing and time it. Appends the result to docs/build-log.md,
# which is where the "rebuilt in ~15 minutes" number in the README comes from.
#
#   ./scripts/rebuild_timed.sh          # apply only
#   ./scripts/rebuild_timed.sh --fresh  # destroy first, then apply (the honest measurement)
set -euo pipefail
cd "$(dirname "$0")/../terraform"

if [[ "${1:-}" == "--fresh" ]]; then
  terraform destroy -auto-approve
fi

start=$(date +%s)
terraform apply -auto-approve
end=$(date +%s)
mins=$(( (end - start) / 60 )); secs=$(( (end - start) % 60 ))

terraform output -json > ../ansible/aws_vpn.json
chmod 600 ../ansible/aws_vpn.json

line="| $(date +%Y-%m-%d) | terraform apply ${1:-} | ${mins}m ${secs}s | $(terraform state list | wc -l | tr -d ' ') resources |"
echo "$line" >> ../docs/build-log.md
echo "Done in ${mins}m ${secs}s. Logged to docs/build-log.md. VPN details -> ansible/aws_vpn.json"
