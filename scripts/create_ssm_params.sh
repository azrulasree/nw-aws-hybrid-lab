#!/usr/bin/env bash
# Create the secrets the monitoring host reads at boot, in SSM Parameter Store (SecureString).
# Run once per AWS account. Values are prompted for and never written to disk or Terraform state.
#
#   ./scripts/create_ssm_params.sh            # region from AWS_REGION, default ap-southeast-1
set -euo pipefail
REGION="${AWS_REGION:-ap-southeast-1}"
PREFIX="${SSM_PREFIX:-/nw-lab}"

put() {
  local name="$1" prompt="$2" value
  read -r -s -p "$prompt: " value; echo
  [[ -z "$value" ]] && { echo "  skipped $PREFIX/$name"; return; }
  aws ssm put-parameter --region "$REGION" --name "$PREFIX/$name" --type SecureString \
    --value "$value" --overwrite >/dev/null
  echo "  saved $PREFIX/$name"
}

echo "Secrets for the monitoring host ($REGION, $PREFIX). Leave optional ones empty to skip."
put db_password            "Postgres password for Zabbix"
put zabbix_admin_password  "Zabbix Admin password (8+ chars, must not contain 'zabbix' or 'admin')"
put grafana_admin_password "Grafana admin password"
put device_username        "Router/switch SSH username (for config backups)"
put device_password        "Router/switch SSH password"
put snmpv3_user            "SNMPv3 username (optional, default zabbix)"
put snmpv3_auth_pass       "SNMPv3 auth passphrase (8+ chars)"
put snmpv3_priv_pass       "SNMPv3 privacy passphrase (8+ chars)"
put telegram_bot_token     "Telegram bot token from @BotFather (optional)"
put telegram_chat_id       "Telegram chat ID (optional)"
