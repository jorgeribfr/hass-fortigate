"""Tests for FortiGate button platform."""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.const import ATTR_ENTITY_ID, EntityCategory
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fortigate.button import (
    FortiGateClearTrackedDevicesButton,
    async_setup_entry,
)
from custom_components.fortigate.const import DOMAIN
from custom_components.fortigate.coordinator import FortiGateCoordinatorData
from custom_components.fortigate.device_manager import async_clear_tracked_devices
from tests.common import UNIQUE_ID


async def test_button_setup_entry(hass, mock_config_entry, mock_api, mock_dns) -> None:
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    entity_id = er.async_get(hass).async_get_entity_id(
        BUTTON_DOMAIN, DOMAIN, f"{UNIQUE_ID}_clear_tracked_devices"
    )
    entity = er.async_get(hass).async_get(entity_id)
    assert entity is not None
    assert entity.entity_category == EntityCategory.CONFIG
    assert hass.states.get(entity_id) is not None

    await hass.config_entries.async_unload(mock_config_entry.entry_id)


async def test_button_press_removes_tracked_devices(
    hass, mock_config_entry, mock_api, mock_dns
) -> None:
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)

    trackers_before = [
        entity
        for entity in entity_reg.entities.values()
        if entity.domain == "device_tracker"
        and entity.config_entry_id == mock_config_entry.entry_id
    ]
    assert trackers_before

    hub = next(
        device
        for device in device_reg.devices.values()
        if mock_config_entry.entry_id in device.config_entries
        and (DOMAIN, UNIQUE_ID) in device.identifiers
    )
    client = device_reg.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:ff")},
        via_device=(DOMAIN, UNIQUE_ID),
        name="stale client",
    )
    assert client.id != hub.id

    entity_id = entity_reg.async_get_entity_id(
        BUTTON_DOMAIN, DOMAIN, f"{UNIQUE_ID}_clear_tracked_devices"
    )
    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    await hass.async_block_till_done()

    trackers_after = [
        entity
        for entity in entity_reg.entities.values()
        if entity.domain == "device_tracker"
        and entity.config_entry_id == mock_config_entry.entry_id
    ]
    assert trackers_after == []
    assert device_reg.async_get(hub.id) is not None
    assert device_reg.async_get(client.id) is None
    assert hass.data[DOMAIN][mock_config_entry.entry_id]["device_manager"].devices == {}

    await hass.config_entries.async_unload(mock_config_entry.entry_id)


async def test_clear_tracked_devices_keeps_shared_devices(
    hass, mock_config_entry
) -> None:
    other_entry = MockConfigEntry(domain="unifi", data={}, entry_id="other-entry")
    other_entry.add_to_hass(hass)
    device_reg = dr.async_get(hass)
    entity_reg = er.async_get(hass)

    hub = device_reg.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, UNIQUE_ID)},
        name="FortiGate HOME",
    )
    tracker = entity_reg.async_get_or_create(
        "device_tracker",
        DOMAIN,
        "aa:bb:cc:dd:ee:ff",
        config_entry=mock_config_entry,
        suggested_object_id="laptop_1",
    )
    entity_reg.async_get_or_create(
        "sensor",
        "unifi",
        "other-sensor",
        config_entry=other_entry,
        suggested_object_id="other_sensor",
    )
    activity = entity_reg.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{UNIQUE_ID}_aa:bb:cc:dd:ee:ff_activity",
        config_entry=mock_config_entry,
        suggested_object_id="laptop_1_activity",
    )
    other = device_reg.async_get_or_create(
        config_entry_id=other_entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:ff")},
        name="shared laptop",
    )
    device_reg.async_update_device(
        other.id, add_config_entry_id=mock_config_entry.entry_id
    )

    removed = async_clear_tracked_devices(hass, mock_config_entry)
    assert removed >= 1
    assert entity_reg.async_get(tracker.entity_id) is None
    assert entity_reg.async_get(activity.entity_id) is None
    assert device_reg.async_get(hub.id) is not None
    assert device_reg.async_get(other.id) is not None


async def test_button_setup_without_coordinator(hass, mock_config_entry) -> None:
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][mock_config_entry.entry_id] = {}
    added = []

    def _add(entities, update_before_add=False):  # noqa: ANN001
        added.extend(entities)

    await async_setup_entry(hass, mock_config_entry, _add)
    assert added == []


def test_button_device_info_non_dict_results(mock_config_entry) -> None:
    coordinator = MagicMock()
    coordinator.data = FortiGateCoordinatorData(
        status={"serial": "FG100", "results": ["bad"]}
    )
    button = FortiGateClearTrackedDevicesButton(coordinator, mock_config_entry)
    assert button.device_info is not None
    assert button.unique_id == f"{UNIQUE_ID}_clear_tracked_devices"
