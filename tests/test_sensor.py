"""Tests for FortiGate sensor platform."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from homeassistant.helpers.dispatcher import async_dispatcher_send

from custom_components.fortigate.const import (
    DOMAIN,
    SIGNAL_DEVICE_NEW,
    SIGNAL_DEVICES_CLEARED,
)
from custom_components.fortigate.coordinator import (
    FortiGateCoordinatorData,
    FortiGateDataUpdateCoordinator,
)
from custom_components.fortigate.device_manager import FortiGateDeviceManager
from custom_components.fortigate.sensor import (
    FortiGateDeviceActivitySensor,
    FortiGateInterfaceRateSensor,
    FortiGateSystemSensor,
    SYSTEM_SENSORS,
    async_setup_entry,
)
from tests.common import RESOURCE_RESPONSE, STATUS_RESPONSE


@pytest.fixture
def loaded_coordinator(hass, mock_config_entry):
    api = AsyncMock()
    coordinator = FortiGateDataUpdateCoordinator(hass, mock_config_entry, api)
    coordinator.data = FortiGateCoordinatorData(
        status=STATUS_RESPONSE,
        resources=RESOURCE_RESPONSE["results"],
        interface_rates={"port1": {"download": 100.0, "upload": 50.0}},
    )
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][mock_config_entry.entry_id] = {"coordinator": coordinator}
    return coordinator


async def test_sensor_setup_entry(hass, mock_config_entry, loaded_coordinator) -> None:
    added = []

    def _add(entities, update_before_add=False):  # noqa: ANN001
        added.extend(entities)

    await async_setup_entry(hass, mock_config_entry, _add)
    assert len(added) == len(SYSTEM_SENSORS) + 4


def test_system_sensor_values(mock_config_entry, loaded_coordinator) -> None:
    description = SYSTEM_SENSORS[0]
    sensor = FortiGateSystemSensor(loaded_coordinator, mock_config_entry, description)
    assert sensor.native_value == 5.0

    firmware = next(d for d in SYSTEM_SENSORS if d.key == "firmware_version")
    assert FortiGateSystemSensor(loaded_coordinator, mock_config_entry, firmware).native_value == "8.0.0 build 167"


def test_interface_rate_sensor(mock_config_entry, loaded_coordinator) -> None:
    sensor = FortiGateInterfaceRateSensor(
        loaded_coordinator, mock_config_entry, "port1", "download"
    )
    assert sensor.native_value == 100.0

    loaded_coordinator.data.interface_rates = {}
    assert sensor.native_value is None

    loaded_coordinator.data.interface_rates = {"port1": {}}
    assert sensor.native_value is None


def test_device_activity_sensor(mock_config_entry, loaded_coordinator) -> None:
    loaded_coordinator.data.device_activity = {
        "00:11:22:33:44:55": {
            "bandwidth": 150,
            "sessions": 4,
            "sentbyte": 10,
            "rcvdbyte": 20,
            "tx_bandwidth": 100,
            "rx_bandwidth": 50,
            "srcaddr": "192.168.1.50",
            "resolved": "laptop-1",
            "srcintf": "port1",
            "apps": [{"name": "HTTPS", "count": 2}],
        }
    }
    sensor = FortiGateDeviceActivitySensor(
        loaded_coordinator, mock_config_entry, None, "00:11:22:33:44:55"
    )
    assert sensor.native_value == 150
    assert sensor.extra_state_attributes["sessions"] == 4
    assert sensor.extra_state_attributes["apps"][0]["name"] == "HTTPS"

    loaded_coordinator.data.device_activity = {}
    assert sensor.native_value == 0


async def test_activity_sensors_follow_devices_and_fortiview(
    hass, mock_config_entry, loaded_coordinator
) -> None:
    api = AsyncMock()
    manager = FortiGateDeviceManager(hass, mock_config_entry.entry_id, api)
    manager.devices = {
        "00:11:22:33:44:55": {"hostname": "laptop-1", "ipv4_address": "192.168.1.50"}
    }
    hass.data[DOMAIN][mock_config_entry.entry_id]["device_manager"] = manager
    loaded_coordinator.data.device_activity = {
        "AA:BB:CC:DD:EE:FF": {"bandwidth": 9, "resolved": "phone"}
    }

    added = []

    def _add(entities, update_before_add=False):  # noqa: ANN001
        added.extend(entities)

    await async_setup_entry(hass, mock_config_entry, _add)
    activity = [entity for entity in added if isinstance(entity, FortiGateDeviceActivitySensor)]
    assert {entity._mac for entity in activity} == {
        "00:11:22:33:44:55",
        "AA:BB:CC:DD:EE:FF",
    }

    manager.devices["11:22:33:44:55:66"] = {"hostname": "new-client"}
    async_dispatcher_send(hass, SIGNAL_DEVICE_NEW.format(entry_id=mock_config_entry.entry_id))
    await hass.async_block_till_done()
    activity = [entity for entity in added if isinstance(entity, FortiGateDeviceActivitySensor)]
    assert any(entity._mac == "11:22:33:44:55:66" for entity in activity)

    async_dispatcher_send(
        hass, SIGNAL_DEVICES_CLEARED.format(entry_id=mock_config_entry.entry_id)
    )
    await hass.async_block_till_done()
    loaded_coordinator.data.device_activity = {
        "22:33:44:55:66:77": {"bandwidth": 1}
    }
    loaded_coordinator.async_update_listeners()
    await hass.async_block_till_done()
    activity = [entity for entity in added if isinstance(entity, FortiGateDeviceActivitySensor)]
    assert any(entity._mac == "22:33:44:55:66:77" for entity in activity)
