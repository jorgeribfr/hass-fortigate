"""FortiGate integration."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN, CONF_VERIFY_SSL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FortiGateAPI
from .const import (
    CONF_DEVICE_SCAN_INTERVAL,
    CONF_DEVICE_TRACKING,
    CONF_VDOM,
    DEFAULT_DEVICE_TRACKING,
    DOMAIN,
)
from .coordinator import FortiGateDataUpdateCoordinator
from .device_manager import FortiGateDeviceManager
from .helpers import devices_for_config_entry, format_firmware

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.DEVICE_TRACKER,
    Platform.BUTTON,
]


def _entry_option(entry: ConfigEntry, key: str, default):  # noqa: ANN001
    """Read config value from options with data fallback."""
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


def _device_tracking_enabled(entry: ConfigEntry) -> bool:
    """Return whether client device tracking is enabled for this entry."""
    return bool(_entry_option(entry, CONF_DEVICE_TRACKING, DEFAULT_DEVICE_TRACKING))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up FortiGate from a config entry."""
    session = async_get_clientsession(hass)
    api = FortiGateAPI(
        session,
        entry.data[CONF_HOST],
        entry.data[CONF_PORT],
        entry.data[CONF_TOKEN],
        entry.data[CONF_VDOM],
        entry.data[CONF_VERIFY_SSL],
    )

    coordinator = FortiGateDataUpdateCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    serial = coordinator.data.status.get("serial") or entry.unique_id or entry.entry_id
    vdom = entry.data[CONF_VDOM]
    status_results = coordinator.data.status.get("results") or {}
    if isinstance(status_results, dict):
        model = status_results.get("model")
    else:
        model = None

    device_registry = dr.async_get(hass)
    device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"{serial}_{vdom}")},
        manufacturer="Fortinet",
        model=model,
        name=f"FortiGate {vdom}",
        sw_version=format_firmware(coordinator.data.status),
    )
    _cleanup_unnamed_devices(hass, entry)

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "api": api,
        "coordinator": coordinator,
    }

    device_manager: FortiGateDeviceManager | None = None
    if _device_tracking_enabled(entry):
        device_manager = FortiGateDeviceManager(hass, entry.entry_id, api)
        hass.data[DOMAIN][entry.entry_id]["device_manager"] = device_manager

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if device_manager is not None:
        await device_manager.async_update_devices()

        async def _update_devices(_now=None) -> None:
            await device_manager.async_update_devices()

        device_unsub = async_track_time_interval(
            hass,
            _update_devices,
            timedelta(seconds=_entry_option(entry, CONF_DEVICE_SCAN_INTERVAL, 30)),
        )
        hass.data[DOMAIN][entry.entry_id]["device_unsub"] = device_unsub
        entry.async_on_unload(device_unsub)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        domain_data = hass.data.get(DOMAIN)
        if domain_data is not None:
            domain_data.pop(entry.entry_id, None)
            if not domain_data:
                hass.data.pop(DOMAIN, None)
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


def _cleanup_unnamed_devices(hass: HomeAssistant, entry: ConfigEntry) -> int:
    """Remove nameless devices left by failed tracker registrations."""
    registry = dr.async_get(hass)
    removed = 0
    for device in devices_for_config_entry(registry, entry.entry_id):
        if device.identifiers or device.connections:
            continue
        if device.name or device.name_by_user:
            continue
        _LOGGER.info("Removing unnamed FortiGate device %s", device.id)
        registry.async_remove_device(device.id)
        removed += 1
    return removed


async def async_remove_config_entry_device(
    hass: HomeAssistant, config_entry: ConfigEntry, device_entry: dr.DeviceEntry
) -> bool:
    """Allow removing tracked devices; keep the FortiGate hub."""
    if not device_entry.identifiers and not device_entry.connections:
        return True
    if device_entry.via_device_id is None:
        return False
    return True
