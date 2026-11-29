"""Small CIDR helpers for the Jinja2 templates.

Uses only the Python standard library, so templates render the same in Ansible and in
tests/render_templates.py without needing netaddr / ansible.utils.
"""
import ipaddress


def cidr_network(cidr):
    """'172.16.0.0/16' -> '172.16.0.0'"""
    return str(ipaddress.ip_network(cidr, strict=False).network_address)


def cidr_netmask(cidr):
    """'172.16.0.0/16' -> '255.255.0.0'"""
    return str(ipaddress.ip_network(cidr, strict=False).netmask)


def cidr_prefixlen(cidr):
    """'172.16.0.0/16' -> 16"""
    return ipaddress.ip_network(cidr, strict=False).prefixlen


def cidr_address(cidr):
    """'172.16.1.2/30' -> '172.16.1.2' (the host part of an interface address)"""
    return str(ipaddress.ip_interface(cidr).ip)


class FilterModule:
    def filters(self):
        return {
            "cidr_network": cidr_network,
            "cidr_netmask": cidr_netmask,
            "cidr_prefixlen": cidr_prefixlen,
            "cidr_address": cidr_address,
        }
