import json

import pytest

from netcheck import __main__ as cli
from netcheck import compare
from netcheck.collect import snapshot_from_outputs


def _snapshot(fixture_text, ios, vrp):
    return {
        "taken_at": "2026-11-29T10:00:00+08:00",
        "devices": {
            "edge-csr1": snapshot_from_outputs("ios_xe", {k: fixture_text(v) for k, v in ios.items()}),
            "core-ce1": snapshot_from_outputs("vrp", {k: fixture_text(v) for k, v in vrp.items()}),
        },
    }


HEALTHY_IOS = {
    "bgp": "ios_bgp_summary.txt",
    "interfaces": "ios_ip_int_brief.txt",
    "ipsec": "ios_ikev2_sa.txt",
    "route_total": "ios_route_summary.txt",
}
HEALTHY_VRP = {
    "bgp": "vrp_bgp_peer.txt",
    "interfaces": "vrp_ip_int_brief.txt",
    "route_total": "vrp_route_statistics.txt",
}
TUNNEL2_DOWN_IOS = {
    **HEALTHY_IOS,
    "bgp": "ios_bgp_summary_tunnel2_down.txt",
    "interfaces": "ios_ip_int_brief_tunnel2_down.txt",
    "ipsec": "ios_ikev2_sa_tunnel2_down.txt",
}


@pytest.fixture
def healthy(fixture_text):
    return _snapshot(fixture_text, HEALTHY_IOS, HEALTHY_VRP)


@pytest.fixture
def tunnel2_down(fixture_text):
    return _snapshot(fixture_text, TUNNEL2_DOWN_IOS, HEALTHY_VRP)


def test_healthy_lab_has_no_health_findings(healthy):
    assert compare.health(healthy) == []


def test_no_change_means_no_findings(healthy):
    assert compare.compare(healthy, healthy) == []


def test_losing_a_tunnel_is_critical(healthy, tunnel2_down):
    findings = compare.compare(healthy, tunnel2_down)
    critical = {(f.check, f.message) for f in findings if f.severity == compare.CRITICAL}
    assert ("bgp", "peer 169.254.10.5 went Established -> Idle") in critical
    assert ("interface", "Tunnel2 went down (up/down)") in critical
    assert ("ipsec", "IKEv2 SA to 198.51.100.20 lost (IN-NEG)") in critical
    assert compare.worst(findings) == compare.CRITICAL


def test_recovery_is_info_only(healthy, tunnel2_down):
    findings = compare.compare(tunnel2_down, healthy)
    assert findings and all(f.severity == compare.INFO for f in findings)


def test_unreachable_device_is_critical(healthy):
    post = json.loads(json.dumps(healthy))
    post["devices"]["core-ce1"] = {"platform": "vrp", "reachable": False, "error": "timed out"}
    findings = compare.compare(healthy, post)
    assert [(f.severity, f.device, f.check) for f in findings] == [(compare.CRITICAL, "core-ce1", "reachability")]


def test_prefix_drop_warning(healthy):
    post = json.loads(json.dumps(healthy))
    post["devices"]["core-ce1"]["bgp"]["172.16.1.1"]["prefixes"] = 2  # 4 -> 2 = 50% drop
    findings = compare.compare(healthy, post)
    assert [(f.severity, f.check) for f in findings] == [(compare.WARNING, "bgp")]


def test_cli_diff_exit_codes(tmp_path, healthy, tunnel2_down):
    pre, post = tmp_path / "pre.json", tmp_path / "post.json"
    pre.write_text(json.dumps(healthy))
    post.write_text(json.dumps(tunnel2_down))
    assert cli.main(["diff", str(pre), str(pre), "--out-dir", str(tmp_path / "a")]) == 0
    assert cli.main(["diff", str(pre), str(post), "--out-dir", str(tmp_path / "b")]) == 1
    html = (tmp_path / "b" / "report.html").read_text()
    assert "CRITICAL" in html and "169.254.10.5" in html


def test_inventory_loader_reads_example_inventory():
    from pathlib import Path

    from netcheck.inventory import load_hosts

    inv = Path(__file__).resolve().parents[2] / "ansible" / "inventory.example.yml"
    assert load_hosts(inv) == [
        {"name": "core-ce1", "host": "172.16.1.2", "platform": "vrp"},
        {"name": "edge-csr1", "host": "172.16.1.1", "platform": "ios_xe"},
    ]
