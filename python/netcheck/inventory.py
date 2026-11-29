"""Read hosts out of the Ansible YAML inventory (all -> children -> hosts, with group vars)."""
from pathlib import Path

import yaml

PLATFORM_BY_NETWORK_OS = {
    "cisco.ios.ios": "ios_xe",
    "community.network.ce": "vrp",
}


def _walk(node, chain, out):
    node = node or {}
    chain = chain + [node.get("vars") or {}]
    for host, hostvars in (node.get("hosts") or {}).items():
        merged = out.setdefault(host, {})
        for layer in chain:
            merged.update(layer)
        merged.update(hostvars or {})
    for child in (node.get("children") or {}).values():
        _walk(child, chain, out)


def load_hosts(path):
    """Return [{'name', 'host', 'platform'}] for every network device in the inventory."""
    data = yaml.safe_load(Path(path).read_text()) or {}
    merged = {}
    _walk(data.get("all"), [], merged)
    hosts = []
    for name, hv in sorted(merged.items()):
        platform = PLATFORM_BY_NETWORK_OS.get(hv.get("ansible_network_os"))
        if platform is None:
            continue
        hosts.append({"name": name, "host": hv.get("ansible_host", name), "platform": platform})
    return hosts
