"""Log in to each device and build a snapshot of its state."""
import datetime as dt
import os

from . import parsers

PLATFORMS = {
    "ios_xe": {
        "netmiko": "cisco_xe",
        "bgp": ("show ip bgp summary", parsers.parse_ios_bgp_summary),
        "interfaces": ("show ip interface brief", parsers.parse_ios_ip_int_brief),
        "ipsec": ("show crypto ikev2 sa", parsers.parse_ios_ikev2_sa),
        "route_total": ("show ip route summary", parsers.parse_ios_route_summary),
    },
    "vrp": {
        "netmiko": "huawei_vrpv8",
        "bgp": ("display bgp peer", parsers.parse_vrp_bgp_peer),
        "interfaces": ("display ip interface brief", parsers.parse_vrp_ip_int_brief),
        "route_total": ("display ip routing-table statistics", parsers.parse_vrp_route_statistics),
    },
}

CHECKS = ("bgp", "interfaces", "ipsec", "route_total")


def snapshot_from_outputs(platform, outputs):
    """Parse a {check: raw_text} dict. Split out so it can be tested without a device."""
    spec = PLATFORMS[platform]
    result = {"platform": platform, "reachable": True, "error": None}
    for check in CHECKS:
        if check not in spec:
            result[check] = None
            continue
        _command, parser = spec[check]
        result[check] = parser(outputs.get(check, ""))
    return result


def collect_device(host, username, password, timeout=30):
    from netmiko import ConnectHandler  # imported here so tests don't need netmiko

    spec = PLATFORMS[host["platform"]]
    conn = ConnectHandler(
        device_type=spec["netmiko"],
        host=host["host"],
        username=username,
        password=password,
        conn_timeout=timeout,
        fast_cli=False,
    )
    try:
        outputs = {check: conn.send_command(spec[check][0]) for check in CHECKS if check in spec}
    finally:
        conn.disconnect()
    return snapshot_from_outputs(host["platform"], outputs)


def collect(hosts, username=None, password=None):
    username = username or os.environ.get("NETCHECK_USERNAME")
    password = password or os.environ.get("NETCHECK_PASSWORD")
    if not username or not password:
        raise SystemExit("Set NETCHECK_USERNAME and NETCHECK_PASSWORD (change.yml does this from the vault).")

    devices = {}
    for host in hosts:
        try:
            devices[host["name"]] = collect_device(host, username, password)
        except Exception as exc:  # one unreachable device must not hide the others
            devices[host["name"]] = {"platform": host["platform"], "reachable": False, "error": str(exc)}
    return {"taken_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "devices": devices}
