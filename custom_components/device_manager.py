"""Device inventory manager for FortiGate."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .api import FortiGateAPI, FortiGateAPIError
from .const import API_MONITOR_DEVICES, SIGNAL_DEVICE_NEW, SIGNAL_DEVICE_UPDATE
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
            self.devices[mac] = device

        async_dispatcher_send(self.hass, self.signal_device_update)
        if new_device:
            async_dispatcher_send(self.hass, self.signal_device_new)

    @callback
    def get_device(self, mac: str) -> dict[str, Any] | None:
        return self.devices.get(mac.upper())
