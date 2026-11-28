#!/usr/bin/env python3
"""Pre/post-change health check for the hybrid lab.

Logs in to every device in the Ansible inventory, collects BGP and interface
state, flags problems and writes a single HTML report. Run once before a change
and once after, then compare the two reports.

Usage:
    python health_check.py --inventory ../ansible/inventory.yml --out report.html
"""
import argparse
import datetime as dt
import os
import re
import sys

import yaml
from jinja2 import Template
from netmiko import ConnectHandler

PLATFORMS = {
    "cisco.ios.ios": {
        "device_type": "cisco_xe",
        "bgp": "show ip bgp summary",
        "intf": "show ip interface brief",
    },
    "community.network.ce": {
        "device_type": "huawei_vrpv8",
        "bgp": "display bgp peer",
        "intf": "display ip interface brief",
    },
}

# Neighbor line: IP ... last column is state or prefix count
BGP_LINE = re.compile(r"^\s*(\d+\.\d+\.\d+\.\d+)\s+.*\s(\S+)\s*$")
ESTABLISHED = {"established"}


def load_hosts(path):
    with open(path) as fh:
        inv = yaml.safe_load(fh)
    common = inv["all"].get("vars", {})
    hosts = []
    for group in inv["all"].get("children", {}).values():
        for name, hv in (group.get("hosts") or {}).items():
            hosts.append({"name": name, **common, **hv})
    return hosts


def parse_bgp(output):
    peers = []
    for line in output.splitlines():
        m = BGP_LINE.match(line)
        if not m:
            continue
        peer, last = m.groups()
        # IOS shows prefix count when Established; VRP shows the state word
        up = last.isdigit() or last.lower() in ESTABLISHED
        peers.append({"peer": peer, "state": last, "up": up})
    return peers


def parse_down_interfaces(output):
    down = []
    for line in output.splitlines():
        cols = line.split()
        if len(cols) >= 5 and "down" in line.lower() and "admin" not in line.lower():
            down.append(cols[0])
    return down


def check_host(h):
    plat = PLATFORMS[h["ansible_network_os"]]
    conn = ConnectHandler(
        device_type=plat["device_type"],
        host=h["ansible_host"],
        username=os.environ.get("LAB_USER"),
        password=os.environ.get("LAB_PASS"),
        fast_cli=False,
    )
    try:
        bgp = parse_bgp(conn.send_command(plat["bgp"]))
        down = parse_down_interfaces(conn.send_command(plat["intf"]))
    finally:
        conn.disconnect()
    issues = [f"BGP peer {p['peer']} is {p['state']}" for p in bgp if not p["up"]]
    issues += [f"Interface {i} is down" for i in down]
    return {"name": h["name"], "bgp": bgp, "down": down, "issues": issues}


REPORT = Template("""<!doctype html><html><head><meta charset="utf-8">
<title>Health check {{ ts }}</title>
<style>body{font-family:sans-serif;margin:2rem}table{border-collapse:collapse;margin-bottom:1.5rem}
td,th{border:1px solid #ccc;padding:4px 10px}.ok{color:#1a7f37}.bad{color:#cf222e;font-weight:bold}</style>
</head><body><h1>Network health check</h1><p>Generated {{ ts }}</p>
{% for r in results %}<h2>{{ r.name }} {% if r.error %}<span class="bad">UNREACHABLE</span>
{% elif r.issues %}<span class="bad">{{ r.issues|length }} issue(s)</span>{% else %}<span class="ok">OK</span>{% endif %}</h2>
{% if r.error %}<p class="bad">{{ r.error }}</p>{% else %}
<table><tr><th>BGP peer</th><th>State / prefixes</th></tr>
{% for p in r.bgp %}<tr><td>{{ p.peer }}</td><td class="{{ 'ok' if p.up else 'bad' }}">{{ p.state }}</td></tr>{% endfor %}</table>
{% for i in r.issues %}<p class="bad">{{ i }}</p>{% endfor %}{% endif %}{% endfor %}
</body></html>""")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", required=True)
    ap.add_argument("--out", default="report.html")
    args = ap.parse_args()

    results = []
    for h in load_hosts(args.inventory):
        try:
            results.append(check_host(h))
        except Exception as exc:  # report unreachable devices instead of stopping
            results.append({"name": h["name"], "error": str(exc), "issues": ["unreachable"]})

    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(args.out, "w") as fh:
        fh.write(REPORT.render(results=results, ts=ts))

    bad = sum(1 for r in results if r["issues"])
    print(f"{len(results)} devices checked, {bad} with issues -> {args.out}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
