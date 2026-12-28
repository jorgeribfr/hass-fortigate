"""MAC OUI vendor lookup via Home Assistant's aiooui dependency."""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

_LOGGER = logging.getLogger(__name__)

_mac_vendors_loaded = False


async def async_load_mac_vendors(_hass: HomeAssistant) -> None:
    """Load the IEEE OUI table once (same approach as core device scanners)."""
    global _mac_vendors_loaded
    if _mac_vendors_loaded:
        return
    try:
        import aiooui
    except ImportError:
        _LOGGER.debug("aiooui is unavailable; skipping MAC vendor enrichment")
        _mac_vendors_loaded = True
        return

    if not aiooui.is_loaded():
        try:
            await aiooui.async_load()
        except OSError:
            _LOGGER.debug("Failed to load aiooui database", exc_info=True)
    _mac_vendors_loaded = True


def lookup_mac_vendor(mac: str) -> str | None:
    """Return the IEEE vendor name for a MAC address, if known."""
    try:
        import aiooui
    except ImportError:
        return None
    if not aiooui.is_loaded():
        return None

    formatted = dr.format_mac(mac)
    vendor = aiooui.get_vendor(formatted)
    if not vendor:
        return None
    cleaned = vendor.strip()
    return cleaned or None