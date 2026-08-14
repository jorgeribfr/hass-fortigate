"""Binary sensor platform for FortiGate."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_VDOM, DOMAIN
from .coordinator import FortiGateDataUpdateCoordinator
from .helpers import slugify


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    coordinator: FortiGateDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id][
        "coordinator"
    ]
    entities: list[BinarySensorEntity] = []

    for index, peer in enumerate(coordinator.data.ha_peers):
        entities.append(FortiGateHAPeerSensor(coordinator, entry, peer, index))

    for index, check in enumerate(coordinator.data.sdwan_health):
        entities.append(FortiGateSdwanHealthSensor(coordinator, entry, check, index))

    async_add_entities(entities)


class FortiGateBinarySensorBase(
    CoordinatorEntity[FortiGateDataUpdateCoordinator], BinarySensorEntity
):
    """Base binary sensor."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: FortiGateDataUpdateCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        vdom = entry.data[CONF_VDOM]
        serial = coordinator.data.status.get("serial") or entry.unique_id or entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{serial}_{vdom}")},
            name=f"FortiGate {vdom}",
            manufacturer="Fortinet",
        )


class FortiGateHAPeerSensor(FortiGateBinarySensorBase):
    """HA peer health sensor."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(
        self,
        coordinator: FortiGateDataUpdateCoordinator,
        entry: ConfigEntry,
        peer: dict[str, Any],
        index: int,
    ) -> None:
        super().__init__(coordinator, entry)
        self._index = index
        serial = peer.get("serial") or peer.get("serial_no") or str(index)
        self._attr_unique_id = f"{entry.unique_id}_ha_peer_{serial}"
        self._attr_name = f"HA peer {serial}"

    @property
    def is_on(self) -> bool | None:
        if self._index >= len(self.coordinator.data.ha_peers):
            return None
        peer = self.coordinator.data.ha_peers[self._index]
        status = str(peer.get("status", peer.get("sync_status", ""))).lower()
        if not status:
            return None
        return status in {"synced", "up", "online", "connected", "ok"}


class FortiGateSdwanHealthSensor(FortiGateBinarySensorBase):
    """SD-WAN health check sensor."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(
        self,
        coordinator: FortiGateDataUpdateCoordinator,
        entry: ConfigEntry,
        check: dict[str, Any],
        index: int,
    ) -> None:
        super().__init__(coordinator, entry)
        self._index = index
        name = check.get("name") or check.get("health-check") or f"sla_{index}"
        self._attr_unique_id = f"{entry.unique_id}_sla_{slugify(str(name))}"
        self._attr_name = f"SLA {name}"

    @property
    def is_on(self) -> bool | None:
        if self._index >= len(self.coordinator.data.sdwan_health):
            return None
        check = self.coordinator.data.sdwan_health[self._index]
        status = check.get("status")
        if isinstance(status, bool):
            return status
        if isinstance(status, (int, float)):
            return status > 0
        status_text = str(status or check.get("state", "")).lower()
        if not status_text:
            return None
        return status_text in {"up", "pass", "alive", "ok", "true"}
