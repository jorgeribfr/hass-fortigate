"""Tests for FortiGate binary sensor platform."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from custom_components.fortigate.const import DOMAIN
from custom_components.fortigate.binary_sensor import (
    FortiGateHAPeerSensor,
    FortiGateSdwanHealthSensor,
    async_setup_entry,
)
from custom_components.fortigate.coordinator import (
    FortiGateCoordinatorData,
    FortiGateDataUpdateCoordinator,
)
from custom_components.fortigate.helpers import parse_sdwan_health_is_on
from tests.common import (
    HA_PEER_RESPONSE,
    SDWAN_FORTIOS8_INTERFACE_MAP_RESPONSE,
    SDWAN_FORTIOS8_RESPONSE,
    SDWAN_LIST_RESPONSE,
    STATUS_RESPONSE,
)


@pytest.fixture
def loaded_coordinator(hass, mock_config_entry):
    api = AsyncMock()
    coordinator = FortiGateDataUpdateCoordinator(hass, mock_config_entry, api)
    coordinator.data = FortiGateCoordinatorData(
        status=STATUS_RESPONSE,
        ha_peers=HA_PEER_RESPONSE["results"],
        sdwan_health=SDWAN_LIST_RESPONSE["results"],
    )
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][mock_config_entry.entry_id] = {"coordinator": coordinator}
    return coordinator


async def test_binary_sensor_setup(hass, mock_config_entry, loaded_coordinator) -> None:
    added = []

    def _add(entities):  # noqa: ANN001
        added.extend(entities)

    await async_setup_entry(hass, mock_config_entry, _add)
    assert len(added) == 4


def test_ha_peer_sensor(mock_config_entry, loaded_coordinator) -> None:
    peer = loaded_coordinator.data.ha_peers[0]
    sensor = FortiGateHAPeerSensor(loaded_coordinator, mock_config_entry, peer, 0)
    assert sensor.is_on is True

    down_peer = loaded_coordinator.data.ha_peers[1]
    down_sensor = FortiGateHAPeerSensor(loaded_coordinator, mock_config_entry, down_peer, 1)
    assert down_sensor.is_on is False

    loaded_coordinator.data.ha_peers = []
    assert sensor.is_on is None

    loaded_coordinator.data.ha_peers = [{"serial": "x"}]
    assert sensor.is_on is None


def test_sdwan_health_sensor(mock_config_entry, loaded_coordinator) -> None:
    check = loaded_coordinator.data.sdwan_health[0]
    sensor = FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, check, 0)
    assert sensor.is_on is True

    bool_check = loaded_coordinator.data.sdwan_health[1]
    bool_sensor = FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, bool_check, 1)
    assert bool_sensor.is_on is True

    loaded_coordinator.data.sdwan_health = [
        {"name": "int", "status": 0},
        {"name": "text", "status": "dead"},
        {"name": "empty"},
    ]
    assert FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, {}, 0).is_on is False
    assert FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, {}, 1).is_on is False
    assert FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, {}, 2).is_on is None

    loaded_coordinator.data.sdwan_health = []
    assert sensor.is_on is None

    fallback = FortiGateSdwanHealthSensor(
        loaded_coordinator,
        mock_config_entry,
        {"health-check": "fallback"},
        0,
    )
    assert fallback.unique_id.endswith("fallback")


def test_sdwan_health_sensor_fortios8_members(
    mock_config_entry, loaded_coordinator
) -> None:
    loaded_coordinator.data.sdwan_health = SDWAN_FORTIOS8_RESPONSE["results"]
    alive = FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, {}, 0)
    dead = FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, {}, 1)
    assert alive.is_on is True
    assert dead.is_on is False


def test_sdwan_health_sensor_fortios8_interface_map(
    mock_config_entry, loaded_coordinator
) -> None:
    loaded_coordinator.data.sdwan_health = [
        {"name": name, **members}
        for name, members in SDWAN_FORTIOS8_INTERFACE_MAP_RESPONSE["results"].items()
    ]
    cloudflare = FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, {}, 0)
    ipv6 = FortiGateSdwanHealthSensor(loaded_coordinator, mock_config_entry, {}, 1)
    assert cloudflare.is_on is True
    assert ipv6.is_on is True
    assert parse_sdwan_health_is_on(loaded_coordinator.data.sdwan_health[0]) is True
    assert parse_sdwan_health_is_on(loaded_coordinator.data.sdwan_health[1]) is True
