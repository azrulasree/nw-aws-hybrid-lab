#!/usr/bin/env python3
"""Configure Zabbix and Grafana alerting from code, so a rebuilt monitoring host needs zero clicks.

Idempotent: safe to run on every boot. Steps:
  1. wait for the API, log in, replace the default Admin password
  2. import the templates in /templates (BGP4-MIB, Cisco IPsec)
  3. create/update one SNMPv3 host per device in devices.json, with vendor + lab templates
  4. enable the built-in Telegram media type and point Admin at the chat
  5. create an action that sends Warning-and-above problems to Telegram
  6. Grafana: Telegram contact point + default notification policy (for the AWS-side
     CloudWatch tunnel alert in grafana/provisioning/alerting/alert-rules.yaml)

Env: ZABBIX_URL, ZABBIX_ADMIN_PASSWORD, SNMPV3_USER, SNMPV3_AUTH_PASS, SNMPV3_PRIV_PASS,
     GRAFANA_URL, GRAFANA_ADMIN_PASSWORD,
     TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID (Telegram is skipped if these are empty),
     DEVICES_FILE (default /config/devices.json), TEMPLATES_DIR (default /templates)
"""
import json
import logging
import os
import sys
import time
from pathlib import Path

import requests

log = logging.getLogger("monitoring-bootstrap")

HOST_GROUP = "Hybrid Lab/Network"
ACTION_NAME = "Hybrid Lab: problems to Telegram"
VENDOR_TEMPLATES = {"ios_xe": "Cisco IOS by SNMP", "vrp": "Huawei VRP by SNMP"}
# The vendor templates already include ICMP ping, so "ICMP Ping" must not be linked again
LAB_TEMPLATES = {
    "ios_xe": ["NW Lab BGP peers by SNMP", "NW Lab Cisco IPsec by SNMP"],
    "vrp": ["NW Lab BGP peers by SNMP"],
}
# SNMPv3 constants from the Zabbix API (hostinterface object)
SNMP_V3, AUTH_PRIV, AUTH_SHA1, PRIV_AES128 = 3, 2, 1, 1
# Warning(2)+Average(3)+High(4)+Disaster(5) -> bitmask 4+8+16+32
SEVERITY_MASK = 60


class ZabbixAPI:
    def __init__(self, url):
        self.url = url.rstrip("/") + "/api_jsonrpc.php"
        self.token = None
        self._id = 0

    def call(self, method, params=None, auth=True):
        self._id += 1
        headers = {"Content-Type": "application/json-rpc"}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        resp = requests.post(self.url, timeout=30, headers=headers,
                             json={"jsonrpc": "2.0", "method": method, "params": params or {}, "id": self._id})
        resp.raise_for_status()
        body = resp.json()
        if "error" in body:
            raise RuntimeError(f"{method}: {body['error'].get('data') or body['error']}")
        return body["result"]

    def login(self, user, password):
        self.token = self.call("user.login", {"username": user, "password": password}, auth=False)


def wait_for_api(api, timeout=600):
    deadline = time.time() + timeout
    while True:
        try:
            version = api.call("apiinfo.version", auth=False)
            log.info("Zabbix API %s is up", version)
            return version
        except Exception as exc:  # web container or DB still starting
            if time.time() > deadline:
                raise SystemExit(f"Zabbix API not reachable after {timeout}s: {exc}")
            log.info("waiting for Zabbix API (%s)", exc.__class__.__name__)
            time.sleep(10)


def login(api, new_password):
    """Log in with the real password; on first boot, log in as Admin/zabbix and change it."""
    if new_password:
        try:
            api.login("Admin", new_password)
            log.info("logged in as Admin")
            return
        except RuntimeError:
            pass
    api.login("Admin", "zabbix")
    if not new_password:
        log.warning("ZABBIX_ADMIN_PASSWORD not set: Admin keeps the default password")
        return
    admin = api.call("user.get", {"filter": {"username": "Admin"}, "output": ["userid"]})[0]
    try:
        api.call("user.update", {"userid": admin["userid"], "current_passwd": "zabbix", "passwd": new_password})
    except RuntimeError as exc:
        # Zabbix password policy: 8+ chars, must not contain "Admin", "Zabbix" or "Administrator"
        raise SystemExit(f"Zabbix rejected ZABBIX_ADMIN_PASSWORD: {exc}")
    log.info("changed the default Admin password")
    api.login("Admin", new_password)


def import_templates(api, templates_dir):
    rules = {
        "template_groups": {"createMissing": True, "updateExisting": True},
        "templates": {"createMissing": True, "updateExisting": True},
        "items": {"createMissing": True, "updateExisting": True, "deleteMissing": True},
        "triggers": {"createMissing": True, "updateExisting": True, "deleteMissing": True},
        "discoveryRules": {"createMissing": True, "updateExisting": True, "deleteMissing": True},
        "valueMaps": {"createMissing": True, "updateExisting": True},
        "templateLinkage": {"createMissing": True},
    }
    for path in sorted(Path(templates_dir).glob("*.yaml")):
        api.call("configuration.import", {"format": "yaml", "source": path.read_text(), "rules": rules})
        log.info("imported template %s", path.name)


def ensure_group(api, name):
    found = api.call("hostgroup.get", {"filter": {"name": [name]}, "output": ["groupid"]})
    if found:
        return found[0]["groupid"]
    return api.call("hostgroup.create", {"name": name})["groupids"][0]


def template_ids(api, names):
    found = api.call("template.get", {"filter": {"host": names}, "output": ["templateid", "host"]})
    missing = set(names) - {t["host"] for t in found}
    if missing:
        log.warning("templates not found, skipped: %s", ", ".join(sorted(missing)))
    return [{"templateid": t["templateid"]} for t in found]


def ensure_host(api, device, groupid, snmp):
    templates = template_ids(api, [VENDOR_TEMPLATES[device["platform"]], *LAB_TEMPLATES[device["platform"]]])
    interface = {
        "type": 2, "main": 1, "useip": 1, "ip": device["ip"], "dns": device.get("fqdn", ""), "port": "161",
        "details": {
            "version": SNMP_V3, "bulk": 1, "securityname": snmp["user"], "securitylevel": AUTH_PRIV,
            "authprotocol": AUTH_SHA1, "authpassphrase": snmp["auth"],
            "privprotocol": PRIV_AES128, "privpassphrase": snmp["priv"], "contextname": "",
        },
    }
    tags = [{"tag": "platform", "value": device["platform"]}, {"tag": "site", "value": "onprem"}]
    existing = api.call("host.get", {"filter": {"host": [device["name"]]}, "output": ["hostid"],
                                     "selectInterfaces": ["interfaceid", "type"]})
    if not existing:
        api.call("host.create", {"host": device["name"], "groups": [{"groupid": groupid}],
                                 "interfaces": [interface], "templates": templates, "tags": tags})
        log.info("created host %s (%s)", device["name"], device["ip"])
        return
    host = existing[0]
    snmp_if = next((i for i in host["interfaces"] if int(i["type"]) == 2), None)
    if snmp_if:
        api.call("hostinterface.update", {"interfaceid": snmp_if["interfaceid"],
                                          **{k: v for k, v in interface.items() if k != "main"}})
    api.call("host.update", {"hostid": host["hostid"], "groups": [{"groupid": groupid}],
                             "templates": templates, "tags": tags})
    log.info("updated host %s (%s)", device["name"], device["ip"])


def setup_telegram(api, token, chat_id, groupid):
    if not token or not chat_id:
        log.warning("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set: skipping Telegram alerting")
        return
    media = api.call("mediatype.get", {"filter": {"name": "Telegram"}, "output": ["mediatypeid", "parameters"]})
    if not media:
        log.error("built-in Telegram media type not found; import it from the Zabbix git repo")
        return
    media = media[0]
    # Built-in Zabbix 7.0 Telegram webhook: set the token, send plain text (no parse mode)
    overrides = {"api_token": token, "api_parse_mode": ""}
    params = [{"name": p["name"], "value": overrides.get(p["name"], p["value"])} for p in media["parameters"]]
    api.call("mediatype.update", {"mediatypeid": media["mediatypeid"], "status": 0, "parameters": params})

    admin = api.call("user.get", {"filter": {"username": "Admin"}, "output": ["userid"]})[0]
    api.call("user.update", {"userid": admin["userid"], "medias": [{
        "mediatypeid": media["mediatypeid"], "sendto": str(chat_id), "active": 0,
        "severity": SEVERITY_MASK, "period": "1-7,00:00-24:00",
    }]})

    if api.call("action.get", {"filter": {"name": ACTION_NAME}, "output": ["actionid"]}):
        log.info("Telegram enabled; action already exists")
        return
    api.call("action.create", {
        "name": ACTION_NAME,
        "eventsource": 0,
        "status": 0,
        "esc_period": "1h",
        "filter": {"evaltype": 1, "conditions": [
            {"conditiontype": 0, "operator": 0, "value": groupid},  # host group = Hybrid Lab
            {"conditiontype": 4, "operator": 5, "value": "2"},      # severity >= Warning
        ]},
        "operations": [{"operationtype": 0, "esc_step_from": 1, "esc_step_to": 1,
                        "opmessage": {"default_msg": 1, "mediatypeid": media["mediatypeid"]},
                        "opmessage_usr": [{"userid": admin["userid"]}]}],
        "recovery_operations": [{"operationtype": 11, "opmessage": {"default_msg": 1}}],
    })
    log.info("Telegram enabled and alert action created")


def setup_grafana_telegram(url, password, token, chat_id):
    """Contact point + policy through the Grafana API.

    Not done with file provisioning on purpose: Grafana expands env vars and then re-types the
    value, so a numeric chat ID such as -1001234567890 becomes a number and Grafana fails to start.
    """
    if not token or not chat_id or not password:
        log.warning("Grafana Telegram contact point skipped (token, chat ID or Grafana password missing)")
        return
    session = requests.Session()
    session.auth = ("admin", password)
    base = url.rstrip("/") + "/api/v1/provisioning"
    contact = {
        "uid": "telegram-lab", "name": "telegram", "type": "telegram", "disableResolveMessage": False,
        "settings": {"bottoken": token, "chatid": str(chat_id)},
    }
    existing = session.get(f"{base}/contact-points", params={"name": "telegram"}, timeout=30)
    existing.raise_for_status()
    if any(c.get("uid") == "telegram-lab" for c in existing.json()):
        resp = session.put(f"{base}/contact-points/telegram-lab", json=contact, timeout=30)
    else:
        resp = session.post(f"{base}/contact-points", json=contact, timeout=30)
    resp.raise_for_status()
    policy = {"receiver": "telegram", "group_by": ["alertname", "TunnelIpAddress"],
              "group_wait": "30s", "group_interval": "5m", "repeat_interval": "4h"}
    session.put(f"{base}/policies", json=policy, timeout=30).raise_for_status()
    log.info("Grafana Telegram contact point and notification policy configured")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    api = ZabbixAPI(os.environ.get("ZABBIX_URL", "http://zabbix-web:8080"))
    wait_for_api(api)
    login(api, os.environ.get("ZABBIX_ADMIN_PASSWORD"))
    import_templates(api, os.environ.get("TEMPLATES_DIR", "/templates"))

    groupid = ensure_group(api, HOST_GROUP)
    devices = json.loads(Path(os.environ.get("DEVICES_FILE", "/config/devices.json")).read_text())
    snmp = {"user": os.environ.get("SNMPV3_USER") or "zabbix",
            "auth": os.environ["SNMPV3_AUTH_PASS"], "priv": os.environ["SNMPV3_PRIV_PASS"]}
    for device in devices:
        ensure_host(api, device, groupid, snmp)

    token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    setup_telegram(api, token, chat_id, groupid)
    setup_grafana_telegram(os.environ.get("GRAFANA_URL", "http://grafana:3000"),
                           os.environ.get("GRAFANA_ADMIN_PASSWORD"), token, chat_id)
    log.info("bootstrap complete: %d devices", len(devices))
    return 0


if __name__ == "__main__":
    sys.exit(main())
