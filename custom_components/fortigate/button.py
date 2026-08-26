"""Button platform for FortiGate."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo

from .const import BRAND_ICON_URL, CONF_VDOM, DOMAIN
from .coordinator import FortiGateDataUpdateCoordinator
from .device_manager import async_clear_tracked_devices
from .helpers import format_firmware


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    stored = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    coordinator: FortiGateDataUpdateCoordinator | None = stored.get("coordinator")
    if coordinator is None:
        return
    async_add_entities([FortiGateClearTrackedDevicesButton(coordinator, entry)])


class FortiGateClearTrackedDevicesButton(ButtonEntity):
    """Delete all FortiGate-tracked client devices from Home Assistant."""

    _attr_has_entity_name = True
    _attr_translation_key = "clear_tracked_devices"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:account-multiple-remove"
    _attr_entity_picture = BRAND_ICON_URL

    def __init__(
        self,
        coordinator: FortiGateDataUpdateCoordinator,
        entry: ConfigEntry,
    ) -> None:
        self._entry = entry
        vdom = entry.data[CONF_VDOM]
        serial = coordinator.data.status.get("serial") or entry.unique_id or entry.entry_id
        results = coordinator.data.status.get("results") or {}
        model = results.get("model") if isinstance(results, dict) else None
        self._attr_unique_id = f"{entry.unique_id}_clear_tracked_devices"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{serial}_{vdom}")},
            name=f"FortiGate {vdom}",
            manufacturer="Fortinet",
            model=model,
            sw_version=format_firmware(coordinator.data.status),
        )

    async def async_press(self) -> None:
        async_clear_tracked_devices(self.hass, self._entry)
