"""Device inventory manager for FortiGate."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .api import FortiGateAPI, FortiGateAPIError
from .const import (
    API_MONITOR_DEVICES,
    DEVICE_RDNS_HOSTNAME,
    RDNS_LOOKUP_CONCURRENCY,
    SIGNAL_DEVICE_NEW,
    SIGNAL_DEVICE_UPDATE,
)
from .dns import async_lookup_ptr
from .helpers import get_device_mac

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
        for device in results:
            if not isinstance(device, dict):
                continue
            mac = get_device_mac(device)
            if not mac:
                _LOGGER.debug("Skipping device without MAC: %s", device)
                continue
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

        await self._async_enrich_rdns()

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
            if not ip or ip == "0.0.0.0":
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

    @callback
    def get_device(self, mac: str) -> dict[str, Any] | None:
        return self.devices.get(mac.upper())
