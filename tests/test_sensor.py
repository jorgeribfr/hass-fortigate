"""Tests for FortiGate sensor platform."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from custom_components.fortigate.const import DOMAIN
from custom_components.fortigate.coordinator import (
    FortiGateCoordinatorData,
    FortiGateDataUpdateCoordinator,
)
from custom_components.fortigate.sensor import (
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

    def _add(entities):  # noqa: ANN001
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
