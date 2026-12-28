"""Sensor platform for FortiGate."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfDataRate,
    EntityCategory,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    BRAND_ICON_URL,
    CONF_INTERFACES,
    CONF_VDOM,
    DOMAIN,
    SIGNAL_DEVICE_NEW,
    SIGNAL_DEVICES_CLEARED,
)
from .coordinator import FortiGateDataUpdateCoordinator
from .device_manager import FortiGateDeviceManager
from .helpers import (
    format_firmware,
    get_device_display_name,
    get_resource_current,
    slugify,
    via_hub_device_info,
)


@dataclass(frozen=True, kw_only=True)
class FortiGateSensorDescription(SensorEntityDescription):
    """FortiGate sensor description."""

    value_fn: Callable[[FortiGateDataUpdateCoordinator], float | str | None]


SYSTEM_SENSORS: tuple[FortiGateSensorDescription, ...] = (
    FortiGateSensorDescription(
        key="cpu_usage",
        translation_key="cpu_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator: get_resource_current(coordinator.data.resources, "cpu"),
    ),
    FortiGateSensorDescription(
        key="memory_usage",
        translation_key="memory_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator: get_resource_current(coordinator.data.resources, "mem"),
    ),
    FortiGateSensorDescription(
        key="disk_usage",
        translation_key="disk_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator: get_resource_current(coordinator.data.resources, "disk"),
    ),
    FortiGateSensorDescription(
        key="sessions_ipv4",
        translation_key="sessions_ipv4",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator: get_resource_current(coordinator.data.resources, "session"),
    ),
    FortiGateSensorDescription(
        key="sessions_ipv6",
        translation_key="sessions_ipv6",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator: get_resource_current(coordinator.data.resources, "session6"),
    ),
    FortiGateSensorDescription(
        key="session_setup_rate",
        translation_key="session_setup_rate",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator: get_resource_current(coordinator.data.resources, "setuprate"),
    ),
    FortiGateSensorDescription(
        key="firmware_version",
        translation_key="firmware_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda coordinator: format_firmware(coordinator.data.status),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    coordinator: FortiGateDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id][
        "coordinator"
    ]
    entities: list[SensorEntity] = [
        FortiGateSystemSensor(coordinator, entry, description)
        for description in SYSTEM_SENSORS
    ]

    interfaces = entry.options.get(CONF_INTERFACES, entry.data[CONF_INTERFACES])
    for interface in interfaces:
        entities.append(
            FortiGateInterfaceRateSensor(coordinator, entry, interface, "download")
        )
        entities.append(
            FortiGateInterfaceRateSensor(coordinator, entry, interface, "upload")
        )

    async_add_entities(entities)

    stored = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    manager: FortiGateDeviceManager | None = stored.get("device_manager")
    tracked: set[str] = set()

    def _activity_macs() -> set[str]:
        macs = {mac.upper() for mac in coordinator.data.device_activity}
        if manager is not None:
            macs.update(mac.upper() for mac in manager.devices)
        return macs

    @callback
    def add_activity_sensors(*, defer: bool) -> None:
        new_entities: list[SensorEntity] = []
        for mac in sorted(_activity_macs()):
            if mac in tracked:
                continue
            tracked.add(mac)
            new_entities.append(
                FortiGateDeviceActivitySensor(coordinator, entry, manager, mac)
            )
        if not new_entities:
            return
        if defer:
            @callback
            def _register_entities() -> None:
                async_add_entities(new_entities, True)

            hass.loop.call_soon(_register_entities)
            return
        async_add_entities(new_entities, True)

    @callback
    def handle_activity_update() -> None:
        add_activity_sensors(defer=True)

    entry.async_on_unload(coordinator.async_add_listener(handle_activity_update))
    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_DEVICE_NEW.format(entry_id=entry.entry_id),
            handle_activity_update,
        )
    )
    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_DEVICES_CLEARED.format(entry_id=entry.entry_id),
            lambda: tracked.clear(),
        )
    )
    add_activity_sensors(defer=False)


class FortiGateSensorBase(CoordinatorEntity[FortiGateDataUpdateCoordinator], SensorEntity):
    """Base FortiGate sensor."""

    _attr_has_entity_name = True
    _attr_entity_picture = BRAND_ICON_URL

    def __init__(
        self,
        coordinator: FortiGateDataUpdateCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        vdom = entry.data[CONF_VDOM]
        serial = coordinator.data.status.get("serial") or entry.unique_id or entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{serial}_{vdom}")},
            name=f"FortiGate {vdom}",
            manufacturer="Fortinet",
            model=(coordinator.data.status.get("results") or {}).get("model"),
            sw_version=format_firmware(coordinator.data.status),
        )


class FortiGateSystemSensor(FortiGateSensorBase):
    """Static system metric sensor."""

    entity_description: FortiGateSensorDescription

    def __init__(
        self,
        coordinator: FortiGateDataUpdateCoordinator,
        entry: ConfigEntry,
        description: FortiGateSensorDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        vdom_slug = slugify(entry.data[CONF_VDOM])
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"
        self._attr_translation_key = description.translation_key
        self._attr_entity_registry_enabled_default = True
        self._attr_native_unit_of_measurement = description.native_unit_of_measurement
        self._attr_state_class = description.state_class
        self._attr_entity_category = description.entity_category

    @property
    def native_value(self) -> float | str | None:
        return self.entity_description.value_fn(self.coordinator)


class FortiGateInterfaceRateSensor(FortiGateSensorBase):
    """Interface bandwidth rate sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfDataRate.BYTES_PER_SECOND
    _attr_device_class = SensorDeviceClass.DATA_RATE

    def __init__(
        self,
        coordinator: FortiGateDataUpdateCoordinator,
        entry: ConfigEntry,
        interface: str,
        direction: str,
    ) -> None:
        super().__init__(coordinator, entry)
        self._interface = interface
        self._direction = direction
        self._attr_unique_id = f"{entry.unique_id}_interface_{interface}_{direction}"
        self._attr_name = f"{interface} {direction}"

    @property
    def native_value(self) -> float | None:
        rates = self.coordinator.data.interface_rates.get(self._interface)
        if not rates:
            return None
        return rates.get(self._direction)


class FortiGateDeviceActivitySensor(
    CoordinatorEntity[FortiGateDataUpdateCoordinator], SensorEntity
):
    """Per-client activity from FortiView realtime statistics."""

    _attr_has_entity_name = True
    _attr_name = "Activity"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfDataRate.BYTES_PER_SECOND
    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_entity_picture = BRAND_ICON_URL

    def __init__(
        self,
        coordinator: FortiGateDataUpdateCoordinator,
        entry: ConfigEntry,
        manager: FortiGateDeviceManager | None,
        mac: str,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._manager = manager
        self._mac = mac.upper()
        formatted_mac = dr.format_mac(self._mac)
        self._attr_unique_id = f"{entry.unique_id}_{formatted_mac}_activity"
        self._attr_device_info = self._build_device_info()

    def _client_device(self) -> dict[str, Any]:
        if self._manager is None:
            return {}
        return self._manager.get_device(self._mac) or {}

    def _build_device_info(self) -> DeviceInfo:
        display_name = get_device_display_name(self._client_device(), self._mac)
        activity = self.coordinator.data.device_activity.get(self._mac) or {}
        if activity.get("resolved") and display_name == self._mac:
            display_name = str(activity["resolved"])
        info_kwargs: dict[str, Any] = {
            "connections": {(dr.CONNECTION_NETWORK_MAC, dr.format_mac(self._mac))},
            "name": display_name,
        }
        info_kwargs.update(
            via_hub_device_info(
                self.coordinator.hass, self._entry.entry_id, self._entry.unique_id
            )
        )
        return DeviceInfo(**info_kwargs)

    def _activity(self) -> dict[str, Any]:
        return self.coordinator.data.device_activity.get(self._mac) or {}

    @property
    def native_value(self) -> int:
        return int(self._activity().get("bandwidth") or 0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        activity = self._activity()
        attributes = {
            "mac": self._mac,
            "sessions": activity.get("sessions", 0),
            "sentbyte": activity.get("sentbyte", 0),
            "rcvdbyte": activity.get("rcvdbyte", 0),
            "tx_bandwidth": activity.get("tx_bandwidth", 0),
            "rx_bandwidth": activity.get("rx_bandwidth", 0),
            "srcaddr": activity.get("srcaddr"),
            "resolved": activity.get("resolved"),
            "srcintf": activity.get("srcintf"),
            "apps": activity.get("apps") or [],
        }
        return {key: value for key, value in attributes.items() if value not in (None, "")}
