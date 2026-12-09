"""How to reach a camera: web URL, RTSP URL and a same-subnet check."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

RTSP_TEMPLATES = {
    "Hikvision": "rtsp://{ip}:554/Streaming/Channels/101",
    "Axis": "rtsp://{ip}/axis-media/media.amp",
    "Bosch": "rtsp://{ip}/rtsp_tunnel",
}

DEFAULT_PREFIX = 24  # used when the file has no subnet mask for the camera


@dataclass
class LocalAddress:
    interface: str
    ip: str
    prefix: int

    @property
    def network(self) -> ipaddress.IPv4Network:
        return ipaddress.IPv4Network(f"{self.ip}/{self.prefix}", strict=False)


def web_url(ip: str, port: int = 80) -> str:
    return f"http://{ip}" if port in (80, 0) else f"http://{ip}:{port}"


def rtsp_urls(ip: str, vendor: str) -> list[tuple[str, str]]:
    """(vendor, url) pairs. Unknown vendor: all known patterns."""
    if vendor in RTSP_TEMPLATES:
        return [(vendor, RTSP_TEMPLATES[vendor].format(ip=ip))]
    return [(v, t.format(ip=ip)) for v, t in RTSP_TEMPLATES.items()]


def mask_to_prefix(mask: str | None) -> int | None:
    if not mask:
        return None
    try:
        return ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen
    except ValueError:
        return None


@dataclass
class SubnetCheck:
    same_subnet: bool
    message: str


def check_subnet(
    camera_ip: str,
    camera_mask: str | None,
    local: list[LocalAddress],
    reachable: bool | None = None,
) -> SubnetCheck:
    cam = ipaddress.IPv4Address(camera_ip)
    for addr in local:
        if cam in addr.network:
            return SubnetCheck(
                True,
                f"OK: your adapter \"{addr.interface}\" ({addr.ip}/{addr.prefix}) "
                f"is in the same subnet as the camera.",
            )

    prefix = mask_to_prefix(camera_mask) or DEFAULT_PREFIX
    cam_net = ipaddress.IPv4Network(f"{camera_ip}/{prefix}", strict=False)
    mask = str(cam_net.netmask)
    yours = ", ".join(f"{a.ip}/{a.prefix}" for a in local) or "none found"
    note = "" if camera_mask else " (mask assumed, not in the file)"

    if reachable:
        return SubnetCheck(
            False,
            f"Different subnet, but the camera answers ping, so it is reachable "
            f"through a router. Your IPs: {yours}.",
        )
    return SubnetCheck(
        False,
        f"Your PC has no IP in the camera's subnet {cam_net}{note}. "
        f"Your IPs: {yours}.\n"
        f"To reach it, add a free IP from {cam_net} with mask {mask} to your "
        f"network adapter (Windows: Network Connections > adapter > IPv4 > "
        f"Advanced > IP addresses > Add). Make sure no other device uses that IP.",
    )
