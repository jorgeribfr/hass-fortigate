"""Data update coordinator for FortiGate."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FortiGateAPI, FortiGateAPIError, FortiGateAuthError
from .const import (
    API_MONITOR_FORTIVIEW_REALTIME,
    API_MONITOR_HA_PEER,
    API_MONITOR_RESOURCE_USAGE,
    API_MONITOR_SDWAN_HEALTH,
    API_MONITOR_SYSTEM_STATUS,
    CONF_INTERFACES,
    CONF_STATS_INTERVAL,
    DOMAIN,
)
from .helpers import aggregate_device_activity, normalize_sdwan_health_results

_LOGGER = logging.getLogger(__name__)


@dataclass
class FortiGateCoordinatorData:
    """Coordinator payload."""

    status: dict[str, Any] = field(default_factory=dict)
    resources: dict[str, Any] = field(default_factory=dict)
    interfaces: dict[str, dict[str, Any]] = field(default_factory=dict)
    interface_rates: dict[str, dict[str, float]] = field(default_factory=dict)
    ha_peers: list[dict[str, Any]] = field(default_factory=list)
    sdwan_health: list[dict[str, Any]] = field(default_factory=list)
    device_activity: dict[str, dict[str, Any]] = field(default_factory=dict)


class FortiGateDataUpdateCoordinator(DataUpdateCoordinator[FortiGateCoordinatorData]):
    """Fetch FortiGate stats for one VDOM."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: FortiGateAPI,
    ) -> None:
        self.api = api
        self.entry = entry
        interfaces = entry.options.get(CONF_INTERFACES, entry.data[CONF_INTERFACES])
        stats_interval = entry.options.get(CONF_STATS_INTERVAL, entry.data.get(CONF_STATS_INTERVAL, 60))
        self._selected_interfaces = set(interfaces)
        self._prev_iface_bytes: dict[str, tuple[int, int]] = {}
        update_interval = timedelta(seconds=stats_interval)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=update_interval,
            config_entry=entry,
        )

    def set_selected_interfaces(self, interfaces: list[str]) -> None:
        """Update monitored interfaces after options flow."""
        self._selected_interfaces = set(interfaces)
        self._prev_iface_bytes = {
            name: value
            for name, value in self._prev_iface_bytes.items()
            if name in self._selected_interfaces
        }

    async def _async_update_data(self) -> FortiGateCoordinatorData:
        data = FortiGateCoordinatorData()
        try:
            data.status = await self.api.async_get(API_MONITOR_SYSTEM_STATUS)
            resource_resp = await self.api.async_get(API_MONITOR_RESOURCE_USAGE)
            resources = resource_resp.get("results", {})
            data.resources = resources if isinstance(resources, dict) else {}

            iface_map = await self.api.async_list_interfaces()
            for name in self._selected_interfaces:
                if name in iface_map:
                    data.interfaces[name] = iface_map[name]

            data.interface_rates = self._compute_rates(data.interfaces)
            data.ha_peers = await self._fetch_optional_list(API_MONITOR_HA_PEER)
            data.sdwan_health = await self._fetch_optional_sdwan()
            data.device_activity = await self._fetch_device_activity()
        except FortiGateAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except FortiGateAPIError as err:
            raise UpdateFailed(str(err)) from err

        return data

    async def _fetch_optional_list(self, path: str) -> list[dict[str, Any]]:
        try:
            resp = await self.api.async_get(path)
        except FortiGateAPIError:
            return []
        results = resp.get("results", [])
        if isinstance(results, list):
            return [item for item in results if isinstance(item, dict)]
        return []

    async def _fetch_device_activity(self) -> dict[str, dict[str, Any]]:
        """Return per-MAC FortiView activity, or {} when the endpoint is unavailable."""
        try:
            resp = await self.api.async_get(
                API_MONITOR_FORTIVIEW_REALTIME, {"report_by": "source"}
            )
        except FortiGateAPIError:
            return {}
        return aggregate_device_activity(resp.get("results"))

    async def _fetch_optional_sdwan(self) -> list[dict[str, Any]]:
        try:
            resp = await self.api.async_get(API_MONITOR_SDWAN_HEALTH)
        except FortiGateAPIError:
            return []
        return normalize_sdwan_health_results(resp.get("results", []))

    def _compute_rates(
        self, interfaces: dict[str, dict[str, Any]]
    ) -> dict[str, dict[str, float]]:
        rates: dict[str, dict[str, float]] = {}
        interval = self.update_interval.total_seconds() or 60.0
        for name, iface in interfaces.items():
            rx = int(iface.get("rx_bytes", 0))
            tx = int(iface.get("tx_bytes", 0))
            prev = self._prev_iface_bytes.get(name)
            if prev is not None:
                rates[name] = {
                    "download": max(0.0, (rx - prev[0]) / interval),
                    "upload": max(0.0, (tx - prev[1]) / interval),
                }
            self._prev_iface_bytes[name] = (rx, tx)
        return rates
