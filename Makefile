# Common tasks. `make help` lists them.
SHELL := /bin/bash
TF    := terraform -chdir=terraform
ANS   := cd ansible &&

.PHONY: help init plan up down rebuild vpn-vars base vpn change backup test lint render fmt

help: ## Show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-10s %s\n",$$1,$$2}'

# ---- AWS (costs money while it is up: see docs/cost.md) ----
init: ## terraform init
	$(TF) init
plan: ## terraform plan
	$(TF) plan
up: ## Build the AWS side and export VPN details for Ansible
	$(TF) apply
	$(MAKE) vpn-vars
down: ## Destroy everything in AWS
	$(TF) destroy
rebuild: ## Destroy + apply, timed, logged to docs/build-log.md
	./scripts/rebuild_timed.sh --fresh
vpn-vars: ## terraform outputs -> ansible/aws_vpn.json (contains PSKs, git-ignored)
	$(TF) output -json > ansible/aws_vpn.json && chmod 600 ansible/aws_vpn.json

# ---- Devices ----
base: ## Push base config (NTP, logging, SNMPv3)
	$(ANS) ansible-playbook playbooks/base.yml
vpn: ## Push VPN + BGP config and wait for sessions
	$(ANS) ansible-playbook playbooks/vpn_bgp.yml
change: ## Gated change: make change ID=CHG-1 SCOPE=vpn_bgp
	$(ANS) ansible-playbook playbooks/change.yml -e change_id=$(ID) -e change_scope=$(or $(SCOPE),all)
backup: ## Back up configs to S3 now
	$(ANS) ansible-playbook playbooks/backup_to_s3.yml

# ---- Quality (no AWS or devices needed) ----
test: ## All offline tests
	$(TF) test
	cd python && python3 -m pytest -q
	python3 -m pytest -q monitoring/backup
	python3 ansible/tests/render_templates.py --check
render: ## Re-render docs/rendered-configs from the templates
	python3 ansible/tests/render_templates.py
fmt: ## Format Terraform
	$(TF) fmt -recursive
lint: ## Lint everything
	$(TF) fmt -check -recursive
	$(TF) validate
	cd ansible && ansible-lint
	yamllint -s .
