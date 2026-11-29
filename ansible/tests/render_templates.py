#!/usr/bin/env python3
"""Render every device template with the example inventory, offline.

Proves the templates render with no undefined variables (StrictUndefined), and writes the
results to docs/rendered-configs/ so reviewers can read the exact config each device gets.

    python ansible/tests/render_templates.py          # (re)write docs/rendered-configs
    python ansible/tests/render_templates.py --check  # CI: fail if committed output is stale

Uses the same filter plugin as Ansible (ansible/filter_plugins/netfilters.py). Inventory
handling is intentionally simple: all -> group vars -> host vars, which is all this repo uses.
"""
import argparse
import json
import sys
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parents[2]
ANSIBLE = ROOT / "ansible"
OUT = ROOT / "docs" / "rendered-configs"

sys.path.insert(0, str(ANSIBLE / "filter_plugins"))
from netfilters import FilterModule  # noqa: E402

# platform group -> templates rendered for hosts in it (role groups narrow it further)
TEMPLATES = {
    "ios_xe": [("ios_xe/base.j2", None), ("ios_xe/vpn_bgp.j2", "vpn_edge")],
    "vrp": [("vrp/base.j2", None), ("vrp/bgp.j2", "core")],
}


def load_yaml(path):
    return yaml.safe_load(path.read_text()) or {}


def walk_groups(node, name, parents, out):
    """Collect {host: {'groups': [...], 'vars': [...in precedence order]}}."""
    node = node or {}
    chain = parents + [(name, node.get("vars") or {})]
    for host, hvars in (node.get("hosts") or {}).items():
        entry = out.setdefault(host, {"groups": [], "layers": []})
        entry["groups"] += [g for g, _ in chain]
        entry["layers"] += [v for _, v in chain] + [hvars or {}]
    for child, cnode in (node.get("children") or {}).items():
        walk_groups(cnode, child, chain, out)
    return out


def resolve(env, data):
    """Template string values that refer to other vars (e.g. "{{ vault_x }}"), a few passes deep."""
    for _ in range(5):
        changed = False
        for key, value in list(data.items()):
            if isinstance(value, str) and "{{" in value:
                new = env.from_string(value).render(**data)
                if new != value:
                    data[key], changed = new, True
        if not changed:
            return data
    return data


def render_all():
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(ANSIBLE / "templates")),
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters.update(FilterModule().filters())

    inventory = load_yaml(ANSIBLE / "inventory.example.yml")
    group_all = {
        **load_yaml(ANSIBLE / "group_vars" / "all" / "main.yml"),
        **load_yaml(ANSIBLE / "vault.example.yml"),
    }
    tf = json.loads((ANSIBLE / "tests" / "sample_aws_vpn.json").read_text())
    hosts = walk_groups(inventory["all"], "all", [], {})

    rendered = {}
    for host, info in sorted(hosts.items()):
        hostvars = {"inventory_hostname": host, "playbook_dir": str(ANSIBLE / "playbooks"), **group_all}
        for layer in info["layers"]:
            hostvars.update(layer)
        hostvars["vpn"] = tf["vpn_tunnels"]["value"]
        hostvars = resolve(env, hostvars)
        for platform, templates in TEMPLATES.items():
            if platform not in info["groups"]:
                continue
            for template, role in templates:
                if role and role not in info["groups"]:
                    continue
                name = f"{host}__{template.replace('/', '_').removesuffix('.j2')}.cfg"
                rendered[name] = env.get_template(template).render(**hostvars)
    return rendered


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if docs/rendered-configs is out of date")
    args = ap.parse_args()

    rendered = render_all()
    if args.check:
        stale = [n for n, text in rendered.items() if not (OUT / n).exists() or (OUT / n).read_text() != text]
        if stale:
            print("Rendered configs are out of date, run render_templates.py:", *stale, sep="\n  ")
            return 1
        print(f"OK: {len(rendered)} templates render and match docs/rendered-configs/")
        return 0

    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in rendered.items():
        (OUT / name).write_text(text)
        print(f"wrote docs/rendered-configs/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
