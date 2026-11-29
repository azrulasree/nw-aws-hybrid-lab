"""Turn snapshots into findings.

health(): absolute checks on one snapshot (is anything down right now?)
compare(): what got worse between the pre-change and post-change snapshots?
"""
from dataclasses import asdict, dataclass

CRITICAL, WARNING, INFO = "CRITICAL", "WARNING", "INFO"
SEVERITY_ORDER = {CRITICAL: 0, WARNING: 1, INFO: 2}


@dataclass(frozen=True)
class Finding:
    severity: str
    device: str
    check: str
    message: str

    def to_dict(self):
        return asdict(self)


def _sorted(findings):
    return sorted(findings, key=lambda f: (SEVERITY_ORDER[f.severity], f.device, f.check, f.message))


def health(snapshot):
    out = []
    for name, dev in snapshot["devices"].items():
        if not dev.get("reachable"):
            out.append(Finding(CRITICAL, name, "reachability", f"unreachable: {dev.get('error')}"))
            continue
        for peer, p in (dev.get("bgp") or {}).items():
            if not p["up"]:
                out.append(Finding(CRITICAL, name, "bgp", f"BGP peer {peer} (AS {p['asn']}) is {p['state']}"))
        for ifname, i in (dev.get("interfaces") or {}).items():
            # an interface with an IP that is not admin-down should be up
            if i["ip"] and not i["admin_down"] and not i["up"]:
                out.append(Finding(WARNING, name, "interface", f"{ifname} is {i['status']}/{i['protocol']}"))
        for remote, status in (dev.get("ipsec") or {}).items():
            if status != "READY":
                out.append(Finding(CRITICAL, name, "ipsec", f"IKEv2 SA to {remote} is {status}"))
    return _sorted(out)


def _pct_drop(before, after):
    if not before:
        return 0.0
    return (before - after) * 100.0 / before


def compare(pre, post, prefix_drop_pct=20.0, route_drop_pct=10.0):
    out = []
    for name, before in pre["devices"].items():
        after = post["devices"].get(name)
        if after is None:
            out.append(Finding(WARNING, name, "inventory", "device missing from post-check"))
            continue
        if before.get("reachable") and not after.get("reachable"):
            out.append(Finding(CRITICAL, name, "reachability", f"was reachable, now: {after.get('error')}"))
            continue
        if not before.get("reachable"):
            if after.get("reachable"):
                out.append(Finding(INFO, name, "reachability", "now reachable (was not before the change)"))
            continue

        # --- BGP ---
        b_bgp, a_bgp = before.get("bgp") or {}, after.get("bgp") or {}
        for peer, b in b_bgp.items():
            a = a_bgp.get(peer)
            if a is None:
                sev = CRITICAL if b["up"] else WARNING
                out.append(Finding(sev, name, "bgp", f"peer {peer} disappeared"))
            elif b["up"] and not a["up"]:
                out.append(Finding(CRITICAL, name, "bgp", f"peer {peer} went {b['state']} -> {a['state']}"))
            elif not b["up"] and a["up"]:
                out.append(Finding(INFO, name, "bgp", f"peer {peer} came up ({a['prefixes']} prefixes)"))
            elif b["up"] and a["up"] and b["prefixes"] is not None and a["prefixes"] is not None:
                if b["prefixes"] > 0 and a["prefixes"] == 0:
                    out.append(Finding(CRITICAL, name, "bgp", f"peer {peer} now sends 0 prefixes (was {b['prefixes']})"))
                elif _pct_drop(b["prefixes"], a["prefixes"]) > prefix_drop_pct:
                    out.append(Finding(WARNING, name, "bgp",
                                       f"peer {peer} prefixes dropped {b['prefixes']} -> {a['prefixes']}"))
        for peer in a_bgp.keys() - b_bgp.keys():
            out.append(Finding(INFO, name, "bgp", f"new peer {peer} ({a_bgp[peer]['state']})"))

        # --- interfaces ---
        b_if, a_if = before.get("interfaces") or {}, after.get("interfaces") or {}
        for ifname, b in b_if.items():
            a = a_if.get(ifname)
            if not b["up"]:
                if a and a["up"]:
                    out.append(Finding(INFO, name, "interface", f"{ifname} came up"))
                continue
            if a is None:
                out.append(Finding(CRITICAL, name, "interface", f"{ifname} disappeared"))
            elif a["admin_down"]:
                out.append(Finding(WARNING, name, "interface", f"{ifname} was shut down by the change"))
            elif not a["up"]:
                out.append(Finding(CRITICAL, name, "interface", f"{ifname} went down ({a['status']}/{a['protocol']})"))

        # --- IPsec ---
        b_sa, a_sa = before.get("ipsec") or {}, after.get("ipsec") or {}
        for remote, status in b_sa.items():
            if status == "READY" and a_sa.get(remote) != "READY":
                out.append(Finding(CRITICAL, name, "ipsec", f"IKEv2 SA to {remote} lost ({a_sa.get(remote, 'missing')})"))
        for remote in a_sa.keys() - b_sa.keys():
            out.append(Finding(INFO, name, "ipsec", f"new IKEv2 SA to {remote} ({a_sa[remote]})"))

        # --- routing table size ---
        b_rt, a_rt = before.get("route_total"), after.get("route_total")
        if b_rt and a_rt is not None and _pct_drop(b_rt, a_rt) > route_drop_pct:
            out.append(Finding(WARNING, name, "routes", f"routing table shrank {b_rt} -> {a_rt}"))

    return _sorted(out)


def worst(findings):
    if not findings:
        return None
    return min((f.severity for f in findings), key=SEVERITY_ORDER.__getitem__)
