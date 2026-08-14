"""Reverse DNS helpers for FortiGate device naming."""

from __future__ import annotations

import logging
import socket
from ipaddress import AddressValueError, ip_address

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


def _is_valid_ipv4(value: str) -> bool:
    try:
        parsed = ip_address(value)
    except (AddressValueError, ValueError):
        return False
    return parsed.version == 4


def _lookup_ptr_sync(ip: str) -> str | None:
    """Perform a blocking reverse DNS lookup."""
    try:
        hostname, _, _ = socket.gethostbyaddr(ip)
    except (socket.herror, socket.gaierror, OSError):
        return None

    hostname = hostname.rstrip(".").strip()
    if not hostname or hostname == ip:
        return None
    return hostname


async def async_lookup_ptr(hass: HomeAssistant, ip: str) -> str | None:
    """Resolve an IPv4 address to a hostname via reverse DNS."""
    if not _is_valid_ipv4(ip):
        return None

    try:
        return await hass.async_add_executor_job(_lookup_ptr_sync, ip)
    except OSError as err:
        _LOGGER.debug("Reverse DNS lookup failed for %s: %s", ip, err)
        return None
