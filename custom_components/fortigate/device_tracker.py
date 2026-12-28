"""Device tracker platform for FortiGate."""

from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import ScannerEntity
from homeassistant.components.device_tracker.const import SourceType
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SIGNAL_DEVICE_NEW, SIGNAL_DEVICE_UPDATE, SIGNAL_DEVICES_CLEARED
from .device_manager import FortiGateDeviceManager
from .helpers import get_device_display_name

# ScannerEntity caches these via @cached_property; clear after mutating _attr_* fields.
_SCANNER_CACHED_PROPERTIES = frozenset({"ip_address", "mac_address", "hostname"})

DEVICE_ICONS = {
    "iphone": "mdi:cellphone",
    "android": "mdi:android",
    "laptop": "mdi:laptop",
    "computer": "mdi:desktop-tower-monitor",
    "printer": "mdi:printer",
    "television": "mdi:television",
    "router": "mdi:router-wireless",
    "microsoft": "mdi:microsoft-windows",
    "nvidia": "mdi:nvidia",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    stored = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    manager: FortiGateDeviceManager | None = stored.get("device_manager")
    if manager is None:
        return
    tracked: set[str] = set()

    @callback
    def update_devices() -> None:
        new_entities = []
        for mac, device in manager.devices.items():
            normalized_mac = mac.upper()
            if normalized_mac in tracked:
                continue
            new_entities.append(FortiGateDeviceTracker(entry, manager, mac, device))
            tracked.add(normalized_mac)
        if new_entities:
            async_add_entities(new_entities, True)

    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_DEVICE_NEW.format(entry_id=entry.entry_id),
            lambda: update_devices(),
        )
    )
    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_DEVICES_CLEARED.format(entry_id=entry.entry_id),
            lambda: tracked.clear(),
        )
    )
    update_devices()


class FortiGateDeviceTracker(ScannerEntity):
    """FortiGate discovered client on a VDOM."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_source_type = SourceType.ROUTER

    def __init__(
        self,
        entry: ConfigEntry,
        manager: FortiGateDeviceManager,
        mac: str,
        device: dict[str, Any],
    ) -> None:
        self._entry = entry
        self._manager = manager
        self._mac = mac.upper()
        self._device = device
        self._device_registry_name: str | None = None
        formatted_mac = dr.format_mac(mac)
        self._attr_mac_address = formatted_mac
        self._is_online = False
        self._apply_device(device)

    def _clear_scanner_cached_properties(self) -> None:
        for key in _SCANNER_CACHED_PROPERTIES:
            self.__dict__.pop(key, None)

    def _build_device_info(self, display_name: str) -> DeviceInfo:
        """Device registry entry for the tracked client (HA 2026.11+)."""
        if self._entry.unique_id:
            return DeviceInfo(
                connections={(dr.CONNECTION_NETWORK_MAC, self._attr_mac_address)},
                name=display_name,
                via_device=(DOMAIN, self._entry.unique_id),
            )
        return DeviceInfo(
            connections={(dr.CONNECTION_NETWORK_MAC, self._attr_mac_address)},
            name=display_name,
        )

    @callback
    def _sync_device_registry_name(self, display_name: str) -> None:
        """Rename the client device when FortiGate/rDNS data changes."""
        if display_name == self._device_registry_name:
            return
        self._device_registry_name = display_name
        if not getattr(self, "registry_entry", None) or not self.registry_entry.device_id:
            return
        dr.async_get(self.hass).async_update_device(
            self.registry_entry.device_id,
            name=display_name,
        )

    def _apply_device(self, device: dict[str, Any]) -> None:
        self._device = device
        display_name = get_device_display_name(device, self._mac)
        self._attr_device_info = self._build_device_info(display_name)
        self._sync_device_registry_name(display_name)
        hostname = str(
            device.get("hostname") or device.get("rdns_hostname") or ""
        ).strip()
        self._attr_hostname = hostname or None
        ip = device.get("ipv4_address")
        if ip is not None and str(ip).strip():
            self._attr_ip_address = str(ip).strip()
        else:
            self._attr_ip_address = None
        family = str(
            device.get("hardware_family")
            or device.get("hardware_vendor")
            or device.get("device_type")
            or ""
        ).lower()
        self._attr_icon = DEVICE_ICONS.get(family, "mdi:lan-connect")
        self._is_online = bool(device.get("is_online"))
        self._attr_extra_state_attributes = {
            "vdom": device.get("vdom"),
            "hardware_vendor": device.get("hardware_vendor"),
            "hardware_type": device.get("hardware_type"),
            "hardware_family": device.get("hardware_family"),
            "os_name": device.get("os_name"),
            "os_version": device.get("os_version"),
            "last_seen": device.get("last_seen"),
            "online_interfaces": device.get("online_interfaces"),
            "fortigate_hostname": device.get("hostname"),
            "rdns_hostname": device.get("rdns_hostname"),
        }
        self._clear_scanner_cached_properties()

    @property
    def is_connected(self) -> bool:
        return self._is_online

    async def async_added_to_hass(self) -> None:
        """Attach to HA and listen for FortiGate polls."""
        await super().async_added_to_hass()
        if self._attr_device_info and self._attr_device_info.get("name"):
            self._sync_device_registry_name(str(self._attr_device_info["name"]))

        @callback
        def handle_update() -> None:
            device = self._manager.get_device(self._mac)
            if device:
                self._apply_device(device)
            elif self._is_online:
                self._is_online = False
                self._clear_scanner_cached_properties()
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_DEVICE_UPDATE.format(entry_id=self._entry.entry_id),
                handle_update,
            )
        )