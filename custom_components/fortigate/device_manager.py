"""Device inventory manager for FortiGate."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .api import FortiGateAPI, FortiGateAPIError
from .const import (
    API_MONITOR_DEVICES,
    DEVICE_MAC_VENDOR,
    DEVICE_RDNS_HOSTNAME,
    DOMAIN,
    RDNS_LOOKUP_CONCURRENCY,
    SIGNAL_DEVICE_NEW,
    SIGNAL_DEVICE_UPDATE,
    SIGNAL_DEVICES_CLEARED,
    UNROUTABLE_IPV4,
)
from .dns import async_lookup_ptr
from .helpers import (
    device_is_shared_across_config_entries,
    devices_for_config_entry,
    get_device_mac,
    get_resolved_vendor,
)
from .mac_vendor import async_load_mac_vendors, lookup_mac_vendor

_LOGGER = logging.getLogger(__name__)


class FortiGateDeviceManager:
    """Track devices discovered on a VDOM."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        api: FortiGateAPI,
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.api = api
        self.devices: dict[str, dict[str, Any]] = {}
        self._rdns_cache: dict[str, str | None] = {}
        self._rdns_semaphore = asyncio.Semaphore(RDNS_LOOKUP_CONCURRENCY)

    @property
    def signal_device_update(self) -> str:
        return SIGNAL_DEVICE_UPDATE.format(entry_id=self.entry_id)

    @property
    def signal_device_new(self) -> str:
        return SIGNAL_DEVICE_NEW.format(entry_id=self.entry_id)

    async def async_update_devices(self) -> None:
        """Refresh device inventory from FortiGate."""
        try:
            response = await self.api.async_get(API_MONITOR_DEVICES)
        except FortiGateAPIError as err:
            _LOGGER.warning("Device query failed: %s", err)
            return

        results = response.get("results", [])
        if not isinstance(results, list):
            return

        new_device = False
        seen_macs: set[str] = set()
        for device in results:
            if not isinstance(device, dict):
                continue
            mac = get_device_mac(device)
            if not mac:
                _LOGGER.debug("Skipping device without MAC: %s", device)
                continue
            seen_macs.add(mac)
            if mac not in self.devices:
                new_device = True
            previous = self.devices.get(mac, {})
            if not str(device.get("hostname") or "").strip():
                previous_rdns = previous.get(DEVICE_RDNS_HOSTNAME)
                previous_ip = str(previous.get("ipv4_address") or "").strip()
                current_ip = str(device.get("ipv4_address") or "").strip()
                if previous_rdns and previous_ip == current_ip:
                    device[DEVICE_RDNS_HOSTNAME] = previous_rdns
            self.devices[mac] = device

        for mac, cached in self.devices.items():
            if mac in seen_macs:
                continue
            if cached.get("is_online"):
                updated = dict(cached)
                updated["is_online"] = False
                self.devices[mac] = updated

        await self._async_enrich_rdns()
        await self._async_enrich_mac_vendors()

        async_dispatcher_send(self.hass, self.signal_device_update)
        if new_device:
            async_dispatcher_send(self.hass, self.signal_device_new)

    async def _async_enrich_rdns(self) -> None:
        """Add reverse DNS hostnames for devices missing a FortiGate hostname."""
        lookups: list[tuple[str, str]] = []

        for mac, device in self.devices.items():
            if str(device.get("hostname") or "").strip():
                continue
            if str(device.get(DEVICE_RDNS_HOSTNAME) or "").strip():
                continue
            ip = str(device.get("ipv4_address") or "").strip()
            if not ip or ip == UNROUTABLE_IPV4:
                continue
            if ip in self._rdns_cache:
                cached = self._rdns_cache[ip]
                if cached:
                    device[DEVICE_RDNS_HOSTNAME] = cached
                continue
            lookups.append((mac, ip))

        if not lookups:
            return

        async def resolve(mac: str, ip: str) -> None:
            async with self._rdns_semaphore:
                hostname = await async_lookup_ptr(self.hass, ip)
            self._rdns_cache[ip] = hostname
            if hostname:
                self.devices[mac][DEVICE_RDNS_HOSTNAME] = hostname
                _LOGGER.debug("Reverse DNS %s -> %s", ip, hostname)

        await asyncio.gather(*(resolve(mac, ip) for mac, ip in lookups))

    async def _async_enrich_mac_vendors(self) -> None:
        """Add IEEE OUI vendor when FortiGate does not provide hardware_vendor."""
        await async_load_mac_vendors(self.hass)
        for mac, device in self.devices.items():
            if get_resolved_vendor(device):
                continue
            vendor = lookup_mac_vendor(mac)
            if vendor:
                device[DEVICE_MAC_VENDOR] = vendor
                _LOGGER.debug("MAC vendor %s -> %s", mac, vendor)

    @callback
    def get_device(self, mac: str) -> dict[str, Any] | None:
        return self.devices.get(mac.upper())

    def clear(self) -> None:
        """Forget all discovered clients until the next FortiGate poll."""
        self.devices.clear()
        self._rdns_cache.clear()


def async_clear_tracked_devices(hass: HomeAssistant, entry: ConfigEntry) -> int:
    """Remove tracked client entities and devices for a config entry.

    Keeps the FortiGate hub. Devices that also belong to another integration
    are unlinked from this entry instead of deleted. Online clients reappear
    on the next scan if device tracking is still enabled.
    """
    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)

    removed = 0
    for entity in list(entity_reg.entities.values()):
        if entity.config_entry_id != entry.entry_id:
            continue
        if entity.domain == "device_tracker" or (
            entity.domain == "sensor" and str(entity.unique_id or "").endswith("_activity")
        ):
            entity_reg.async_remove(entity.entity_id)
            removed += 1

    entry_devices = devices_for_config_entry(device_reg, entry.entry_id)
    hub_ids = {
        device.id
        for device in entry_devices
        if any(ident[0] == DOMAIN for ident in device.identifiers)
    }
    for device in entry_devices:
        if device.id in hub_ids:
            continue
        if device_is_shared_across_config_entries(device):
            device_reg.async_update_device(
                device.id, remove_config_entry_id=entry.entry_id
            )
            continue
        device_reg.async_remove_device(device.id)

    stored = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    manager = stored.get("device_manager")
    if manager is not None:
        manager.clear()

    async_dispatcher_send(hass, SIGNAL_DEVICES_CLEARED.format(entry_id=entry.entry_id))
    _LOGGER.info("Cleared %s tracked FortiGate device entities", removed)
    return removed
