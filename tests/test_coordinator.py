"""Tests for FortiGate data update coordinator."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fortigate.api import FortiGateAPIError, FortiGateAuthError
from custom_components.fortigate.coordinator import (
    FortiGateCoordinatorData,
    FortiGateDataUpdateCoordinator,
)
from tests.common import (
    ENTRY_DATA,
    ENTRY_ID,
    INTERFACE_RESPONSE,
    SDWAN_FORTIOS8_INTERFACE_MAP_RESPONSE,
    UNIQUE_ID,
)


@pytest.fixture
def coordinator(hass, mock_config_entry):
    api = AsyncMock()
    return FortiGateDataUpdateCoordinator(hass, mock_config_entry, api)


async def test_coordinator_update_success(coordinator, mock_config_entry) -> None:
    coordinator.api.async_get = AsyncMock(
        side_effect=[
            {"serial": "FG100", "version": "8.0.0", "build": 1, "results": {"model": "FG100F"}},
            {"results": {"cpu": [{"current": 1.0}]}},
            {"results": []},
            {"results": []},
            {"results": {"details": []}},
        ]
    )
    coordinator.api.async_list_interfaces = AsyncMock(return_value=INTERFACE_RESPONSE["results"])

    data = await coordinator._async_update_data()
    assert isinstance(data, FortiGateCoordinatorData)
    assert data.status["serial"] == "FG100"
    assert "port1" in data.interfaces

    coordinator._prev_iface_bytes["port1"] = (1000, 500)
    coordinator.api.async_list_interfaces = AsyncMock(
        return_value={
            "port1": {"rx_bytes": 1600, "tx_bytes": 800},
        }
    )
    rates = coordinator._compute_rates({"port1": {"rx_bytes": 1600, "tx_bytes": 800}})
    assert rates["port1"]["download"] == pytest.approx(10.0)
    assert rates["port1"]["upload"] == pytest.approx(5.0)


async def test_coordinator_update_failure(coordinator) -> None:
    coordinator.api.async_get = AsyncMock(side_effect=FortiGateAPIError("fail"))
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_coordinator_auth_failure_triggers_reauth(coordinator) -> None:
    """FortiGateAuthError raises ConfigEntryAuthFailed to trigger re-auth."""
    coordinator.api.async_get = AsyncMock(side_effect=FortiGateAuthError("Unauthorized"))
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_fetch_optional_list(coordinator) -> None:
    coordinator.api.async_get = AsyncMock(return_value={"results": [{"status": "up"}, "bad"]})
    assert await coordinator._fetch_optional_list("monitor/system/ha-peer") == [{"status": "up"}]

    coordinator.api.async_get = AsyncMock(side_effect=FortiGateAPIError("nope"))
    assert await coordinator._fetch_optional_list("monitor/system/ha-peer") == []

    coordinator.api.async_get = AsyncMock(return_value={"results": "bad"})
    assert await coordinator._fetch_optional_list("monitor/system/ha-peer") == []


async def test_fetch_optional_sdwan(coordinator) -> None:
    coordinator.api.async_get = AsyncMock(
        return_value={"results": [{"name": "sla1"}, {"name": "sla2"}]}
    )
    assert len(await coordinator._fetch_optional_sdwan()) == 2

    coordinator.api.async_get = AsyncMock(
        return_value={"results": {"wan1": {"status": "up"}, "bad": "value"}}
    )
    sdwan = await coordinator._fetch_optional_sdwan()
    assert sdwan[0]["name"] == "wan1"

    coordinator.api.async_get = AsyncMock(
        return_value={
            "results": {
                "Cloudflare": [
                    {"interface": "wan1", "state": "alive"},
                    {"interface": "wan2", "state": "dead"},
                ],
                "ignored": "value",
            }
        }
    )
    members = await coordinator._fetch_optional_sdwan()
    assert members[0]["name"] == "Cloudflare"
    assert len(members[0]["members"]) == 2

    coordinator.api.async_get = AsyncMock(
        return_value=SDWAN_FORTIOS8_INTERFACE_MAP_RESPONSE
    )
    mapped = await coordinator._fetch_optional_sdwan()
    assert {item["name"] for item in mapped} == {"Cloudflare", "Cloudflare IPV6"}
    cloudflare = next(item for item in mapped if item["name"] == "Cloudflare")
    assert {member["interface"] for member in cloudflare["members"]} == {
        "agg0.100",
        "agg0.200",
    }
    assert all(member["status"] == "up" for member in cloudflare["members"])

    coordinator.api.async_get = AsyncMock(side_effect=FortiGateAPIError("nope"))
    assert await coordinator._fetch_optional_sdwan() == []

    coordinator.api.async_get = AsyncMock(return_value={"results": None})
    assert await coordinator._fetch_optional_sdwan() == []


def test_compute_rates_zero_interval(hass) -> None:
    entry = MockConfigEntry(domain="fortigate", data=ENTRY_DATA, entry_id=ENTRY_ID, unique_id=UNIQUE_ID)
    entry.add_to_hass(hass)
    api = AsyncMock()
    coord = FortiGateDataUpdateCoordinator(hass, entry, api)
    coord.update_interval = timedelta(seconds=0)
    rates = coord._compute_rates({"port1": {"rx_bytes": 100, "tx_bytes": 50}})
    assert rates == {}


async def test_fetch_device_activity(coordinator) -> None:
    coordinator.api.async_get = AsyncMock(
        return_value={
            "results": {
                "details": [
                    {
                        "srcmac": "00:11:22:33:44:55",
                        "srcaddr": "192.168.1.50",
                        "sessions": 3,
                        "tx_bandwidth": 100,
                        "rx_bandwidth": 40,
                    }
                ]
            }
        }
    )
    activity = await coordinator._fetch_device_activity()
    assert activity["00:11:22:33:44:55"]["bandwidth"] == 140

    coordinator.api.async_get = AsyncMock(side_effect=FortiGateAPIError("nope"))
    assert await coordinator._fetch_device_activity() == {}


def test_set_selected_interfaces(coordinator) -> None:
    coordinator._prev_iface_bytes = {"port1": (1, 2), "old": (3, 4)}
    coordinator.set_selected_interfaces(["port1"])
    assert coordinator._selected_interfaces == {"port1"}
    assert coordinator._prev_iface_bytes == {"port1": (1, 2)}
