"""Pytest fixtures for FortiGate integration tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"

from tests.common import (  # noqa: E402
    DEVICE_RESPONSE,
    ENTRY_DATA,
    ENTRY_ID,
    HA_PEER_RESPONSE,
    INTERFACE_RESPONSE,
    RESOURCE_RESPONSE,
    SDWAN_DICT_RESPONSE,
    SDWAN_LIST_RESPONSE,
    STATUS_RESPONSE,
    UNIQUE_ID,
    VDOM_RESPONSE,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading custom integrations from this repository."""
    return


@pytest.fixture
def mock_config_entry(hass):
    """Create and register a mock FortiGate config entry."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain="fortigate",
        data=ENTRY_DATA.copy(),
        entry_id=ENTRY_ID,
        unique_id=UNIQUE_ID,
        title="192.168.1.230 (HOME)",
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def api_responses():
    """Default FortiGate API response map keyed by path suffix."""
    return {
        "monitor/system/status": STATUS_RESPONSE,
        "monitor/system/resource/usage": RESOURCE_RESPONSE,
        "monitor/system/interface": INTERFACE_RESPONSE,
        "monitor/user/device/query": DEVICE_RESPONSE,
        "cmdb/system/vdom": VDOM_RESPONSE,
        "cmdb/system/interface": {
            "results": [
                {
                    "name": "port1",
                    "alias": "LAN",
                    "description": "Primary LAN",
                    "type": "physical",
                    "role": "lan",
                    "ip": "192.168.1.1 255.255.255.0",
                },
                {
                    "name": "agg0",
                    "alias": "LAG",
                    "type": "aggregate",
                },
                {
                    "name": "agg0.100",
                    "type": "vlan",
                },
            ]
        },
        "monitor/system/ha-peer": HA_PEER_RESPONSE,
        "monitor/virtual-wan/health-check": SDWAN_LIST_RESPONSE,
        "monitor/fortiview/realtime-statistics": {"results": {"details": []}},
    }


@pytest.fixture
def mock_api(api_responses):
    """Patch FortiGateAPI.async_get with canned responses."""

    async def async_get(path: str, params=None):  # noqa: ANN001
        if path in api_responses:
            return api_responses[path]
        raise AssertionError(f"Unexpected API path: {path}")

    with patch(
        "custom_components.fortigate.api.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=async_get),
    ) as mocked:
        yield mocked


@pytest.fixture
def mock_dns():
    """Patch reverse DNS lookups."""

    async def lookup(_hass, ip: str):  # noqa: ANN001
        mapping = {
            "192.168.1.51": "iphone.local",
            "192.168.1.52": "unknown-host.local",
        }
        return mapping.get(ip)

    with patch(
        "custom_components.fortigate.device_manager.async_lookup_ptr",
        new=AsyncMock(side_effect=lookup),
    ) as mocked:
        yield mocked
