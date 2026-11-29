"""Parsers for show/display output. Pure functions: text in, dicts out, no device needed.

Each parser is covered by tests/test_parsers.py against captured sample output in
tests/fixtures/. If your image prints something slightly different, add a fixture
and a test before touching the regex.
"""
import ipaddress
import re

_IPV4 = r"\d{1,3}(?:\.\d{1,3}){3}"


def _is_ipv4(text):
    try:
        ipaddress.IPv4Address(text)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------- BGP
def parse_ios_bgp_summary(text):
    """`show ip bgp summary` (IOS-XE).

    Neighbor        V    AS MsgRcvd MsgSent TblVer InQ OutQ Up/Down  State/PfxRcd
    169.254.10.1    4 64512    1234    1240     25   0    0 03:12:45        3
    172.16.1.2      4 65010       0       0      1   0    0 never    Active

    The last column is a prefix count when the session is Established, otherwise the state.
    """
    peers = {}
    for line in text.splitlines():
        cols = line.split()
        if len(cols) < 10 or not _is_ipv4(cols[0]) or not cols[1].isdigit():
            continue
        last = cols[-1]
        up = last.isdigit()
        peers[cols[0]] = {
            "asn": int(cols[2]),
            "up": up,
            "state": "Established" if up else last,
            "prefixes": int(last) if up else None,
            "uptime": cols[8],
        }
    return peers


def parse_vrp_bgp_peer(text):
    """`display bgp peer` (Huawei VRP).

    Peer            V          AS  MsgRcvd  MsgSent  OutQ  Up/Down       State  PrefRcv
    172.16.1.1      4       65010      230      228     0 03:10:05 Established        6

    Unlike IOS, VRP always prints both the state and PrefRcv, so a peer in Idle still shows
    a number (0) in the last column: the state column has to be read explicitly.
    """
    peers = {}
    for line in text.splitlines():
        cols = line.split()
        if len(cols) < 9 or not _is_ipv4(cols[0]) or not cols[1].isdigit():
            continue
        state = cols[-2]
        up = state.lower() == "established"
        peers[cols[0]] = {
            "asn": int(cols[2]),
            "up": up,
            "state": state,
            "prefixes": int(cols[-1]) if cols[-1].isdigit() else None,
            "uptime": cols[-3],
        }
    return peers


# ---------------------------------------------------------------- interfaces
def parse_ios_ip_int_brief(text):
    """`show ip interface brief` (IOS-XE). Status can be two words: 'administratively down'."""
    interfaces = {}
    for line in text.splitlines():
        cols = line.split()
        if len(cols) < 6 or cols[0] == "Interface" or cols[2] not in ("YES", "NO"):
            continue
        status = " ".join(cols[4:-1])
        protocol = cols[-1]
        interfaces[cols[0]] = {
            "ip": None if cols[1] == "unassigned" else cols[1],
            "status": status,
            "protocol": protocol,
            "admin_down": status.startswith("administratively"),
            "up": status == "up" and protocol == "up",
        }
    return interfaces


_VRP_IF = re.compile(rf"^(\S+)\s+((?:{_IPV4}/\d+)|unassigned)\s+(\S+)\s+(\S+)")


def parse_vrp_ip_int_brief(text):
    """`display ip interface brief` (Huawei VRP V5 and V8).

    Interface                IP Address/Mask      Physical   Protocol  [VPN]
    GE1/0/0                  172.16.1.2/30        up         up        --
    MEth0/0/0                unassigned           *down      down      --
    LoopBack0                172.16.255.1/32      up         up(s)     --

    '*down' = administratively down, '(s)' = spoofing (normal for loopbacks).
    """
    interfaces = {}
    for line in text.splitlines():
        m = _VRP_IF.match(line.strip())
        if not m:
            continue
        name, ip, physical, protocol = m.groups()
        protocol_clean = re.sub(r"\(.*\)", "", protocol)
        interfaces[name] = {
            "ip": None if ip == "unassigned" else ip,
            "status": physical,
            "protocol": protocol,
            "admin_down": physical.startswith("*"),
            "up": physical == "up" and protocol_clean == "up",
        }
    return interfaces


# ---------------------------------------------------------------- IPsec
_IKEV2_SA = re.compile(rf"^\s*(\d+)\s+({_IPV4})/\d+\s+({_IPV4})/\d+\s+\S+\s+(\S+)\s*$")


def parse_ios_ikev2_sa(text):
    """`show crypto ikev2 sa` (IOS-XE) -> {remote_ip: status}. READY means the SA is up."""
    sas = {}
    for line in text.splitlines():
        m = _IKEV2_SA.match(line)
        if m:
            _, _local, remote, status = m.groups()
            # If there are several SAs to one peer (rekey overlap), READY wins
            if sas.get(remote) != "READY":
                sas[remote] = status
    return sas


# ---------------------------------------------------------------- routing table size
def parse_ios_route_summary(text):
    """`show ip route summary` (IOS-XE) -> total number of routes, or None."""
    for line in text.splitlines():
        cols = line.split()
        if cols and cols[0] == "Total" and len(cols) > 1 and cols[1].isdigit():
            return int(cols[1])
    return None


def parse_vrp_route_statistics(text):
    """`display ip routing-table statistics` (Huawei VRP) -> total routes, or None."""
    for line in text.splitlines():
        cols = line.split()
        if cols and cols[0].lower() == "total" and len(cols) > 1 and cols[1].isdigit():
            return int(cols[1])
    m = re.search(r"Summary Prefixes\s*:\s*(\d+)", text)
    return int(m.group(1)) if m else None
