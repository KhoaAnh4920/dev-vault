from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network

from starlette.requests import Request

Address = IPv4Address | IPv6Address
PROXY_NETWORKS = [
    ip_network(cidr) for cidr in ("127.0.0.0/8", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
]
TAILNET_NETWORKS = [ip_network(cidr) for cidr in ("100.64.0.0/10", "fd7a:115c:a1e0::/48")]
UNKNOWN = "unknown"


def parse_address(value: str) -> Address | None:
    try:
        address = ip_address(value.strip())
    except ValueError:
        return None
    mapped = address.ipv4_mapped if isinstance(address, IPv6Address) else None
    return mapped or address


def client_address(request: Request) -> Address | None:
    peer = request.client.host if request.client else ""
    forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
    hops = [parse_address(hop) for hop in [*forwarded.split(","), peer] if hop.strip()]
    for hop in reversed(hops):
        if hop is None or not any(hop in network for network in PROXY_NETWORKS):
            return hop
    return hops[-1] if hops else None


def client_key(address: Address | None) -> str:
    if address is None:
        return UNKNOWN
    if isinstance(address, IPv6Address):
        return str(ip_network(f"{address}/64", strict=False))
    return str(address)


def is_tailnet(address: Address | None) -> bool:
    return address is not None and any(address in network for network in TAILNET_NETWORKS)
