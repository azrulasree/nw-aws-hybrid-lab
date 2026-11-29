from netcheck import parsers


def test_ios_bgp_summary_all_up(fixture_text):
    peers = parsers.parse_ios_bgp_summary(fixture_text("ios_bgp_summary.txt"))
    assert set(peers) == {"169.254.10.1", "169.254.10.5", "172.16.1.2"}
    assert peers["169.254.10.1"] == {
        "asn": 64512, "up": True, "state": "Established", "prefixes": 3, "uptime": "03:12:45",
    }
    assert peers["172.16.1.2"]["asn"] == 65010


def test_ios_bgp_summary_idle_peer(fixture_text):
    peers = parsers.parse_ios_bgp_summary(fixture_text("ios_bgp_summary_tunnel2_down.txt"))
    assert peers["169.254.10.5"]["up"] is False
    assert peers["169.254.10.5"]["state"] == "Idle"
    assert peers["169.254.10.5"]["prefixes"] is None
    assert peers["169.254.10.1"]["up"] is True


def test_ios_bgp_summary_ignores_header_lines():
    # "BGP router identifier 172.16.255.254, ..." contains an IP but is not a neighbor line
    assert parsers.parse_ios_bgp_summary("BGP router identifier 172.16.255.254, local AS number 65010") == {}


def test_vrp_bgp_peer_established(fixture_text):
    peers = parsers.parse_vrp_bgp_peer(fixture_text("vrp_bgp_peer.txt"))
    assert peers == {"172.16.1.1": {
        "asn": 65010, "up": True, "state": "Established", "prefixes": 4, "uptime": "03:10:05",
    }}


def test_vrp_bgp_peer_idle_is_not_up(fixture_text):
    # Regression: the old health_check.py took the last column (PrefRcv = "0"), saw a digit,
    # and reported an Idle Huawei peer as up.
    peers = parsers.parse_vrp_bgp_peer(fixture_text("vrp_bgp_peer_idle.txt"))
    assert peers["172.16.1.1"]["up"] is False
    assert peers["172.16.1.1"]["state"] == "Idle"


def test_ios_ip_int_brief(fixture_text):
    ifs = parsers.parse_ios_ip_int_brief(fixture_text("ios_ip_int_brief.txt"))
    assert ifs["Tunnel1"]["up"] is True
    assert ifs["GigabitEthernet3"]["admin_down"] is True
    assert ifs["GigabitEthernet3"]["status"] == "administratively down"
    assert ifs["GigabitEthernet3"]["ip"] is None
    assert "Interface" not in ifs


def test_ios_ip_int_brief_line_protocol_down(fixture_text):
    ifs = parsers.parse_ios_ip_int_brief(fixture_text("ios_ip_int_brief_tunnel2_down.txt"))
    assert ifs["Tunnel2"] == {
        "ip": "169.254.10.6", "status": "up", "protocol": "down", "admin_down": False, "up": False,
    }


def test_vrp_ip_int_brief(fixture_text):
    ifs = parsers.parse_vrp_ip_int_brief(fixture_text("vrp_ip_int_brief.txt"))
    assert set(ifs) == {"GE1/0/0", "GE1/0/1", "LoopBack0", "MEth0/0/0", "NULL0"}
    assert ifs["LoopBack0"]["up"] is True  # up(s) is normal for a loopback
    assert ifs["MEth0/0/0"]["admin_down"] is True
    assert ifs["GE1/0/0"]["ip"] == "172.16.1.2/30"


def test_ios_ikev2_sa(fixture_text):
    assert parsers.parse_ios_ikev2_sa(fixture_text("ios_ikev2_sa.txt")) == {
        "198.51.100.10": "READY", "198.51.100.20": "READY",
    }
    assert parsers.parse_ios_ikev2_sa(fixture_text("ios_ikev2_sa_tunnel2_down.txt"))["198.51.100.20"] == "IN-NEG"


def test_route_totals(fixture_text):
    assert parsers.parse_ios_route_summary(fixture_text("ios_route_summary.txt")) == 4
    assert parsers.parse_vrp_route_statistics(fixture_text("vrp_route_statistics.txt")) == 11
    assert parsers.parse_ios_route_summary("") is None
