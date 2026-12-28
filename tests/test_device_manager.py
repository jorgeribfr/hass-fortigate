"""Tests for FortiGate device manager."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from custom_components.fortigate.api import FortiGateAPIError
from custom_components.fortigate.const import DEVICE_RDNS_HOSTNAME, SIGNAL_DEVICE_NEW, SIGNAL_DEVICE_UPDATE
from custom_components.fortigate.device_manager import FortiGateDeviceManager
from tests.common import DEVICE_RESPONSE, ENTRY_ID


async def test_device_manager_update_success(hass, mock_dns) -> None:
    api = AsyncMock()
    api.async_get = AsyncMock(return_value=DEVICE_RESPONSE)
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)

    events: list[str] = []

    def capture(signal):  # noqa: ANN001
        def _handler():
            events.append(signal)

        return _handler

    with patch(
        "custom_components.fortigate.device_manager.async_dispatcher_send",
        side_effect=lambda _hass, signal: events.append(signal),
    ):
        await manager.async_update_devices()

    assert "00:11:22:33:44:55" in manager.devices
    assert manager.devices["AA:BB:CC:DD:EE:FF"][DEVICE_RDNS_HOSTNAME] == "iphone.local"
    assert SIGNAL_DEVICE_UPDATE.format(entry_id=ENTRY_ID) in events
    assert SIGNAL_DEVICE_NEW.format(entry_id=ENTRY_ID) in events


async def test_device_manager_marks_missing_clients_offline(hass) -> None:
    api = AsyncMock()
    api.async_get = AsyncMock(return_value={"results": []})
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)
    manager.devices = {
        "00:11:22:33:44:55": {
            "mac": "00:11:22:33:44:55",
            "is_online": True,
            "ipv4_address": "192.168.1.50",
        }
    }

    await manager.async_update_devices()

    assert manager.devices["00:11:22:33:44:55"]["is_online"] is False


async def test_device_manager_api_error(hass) -> None:
    api = AsyncMock()
    api.async_get = AsyncMock(side_effect=FortiGateAPIError("Unauthorized"))
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)
    await manager.async_update_devices()
    assert manager.devices == {}


async def test_device_manager_invalid_results(hass) -> None:
    api = AsyncMock()
    api.async_get = AsyncMock(return_value={"results": "bad"})
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)
    await manager.async_update_devices()
    assert manager.devices == {}


async def test_device_manager_preserves_rdns_on_same_ip(hass, mock_dns) -> None:
    api = AsyncMock()
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)
    manager.devices["AA:BB:CC:DD:EE:FF"] = {
        "ipv4_address": "192.168.1.51",
        DEVICE_RDNS_HOSTNAME: "cached.local",
    }
    api.async_get = AsyncMock(
        return_value={
            "results": [
                {"mac": "AA:BB:CC:DD:EE:FF", "ipv4_address": "192.168.1.51"},
            ]
        }
    )
    await manager.async_update_devices()
    assert manager.devices["AA:BB:CC:DD:EE:FF"][DEVICE_RDNS_HOSTNAME] == "cached.local"


async def test_device_manager_rdns_cache_hit(hass) -> None:
    api = AsyncMock()
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)
    manager._rdns_cache["192.168.1.99"] = "cached.example"
    manager.devices["11:22:33:44:55:66"] = {"ipv4_address": "192.168.1.99"}
    with patch(
        "custom_components.fortigate.device_manager.async_lookup_ptr",
        new=AsyncMock(),
    ) as lookup:
        await manager._async_enrich_rdns()
        lookup.assert_not_called()
    assert manager.devices["11:22:33:44:55:66"][DEVICE_RDNS_HOSTNAME] == "cached.example"


async def test_device_manager_skips_zero_ip(hass) -> None:
    api = AsyncMock()
    api.async_get = AsyncMock(
        return_value={
            "results": [
                {"mac": "11:22:33:44:55:66", "ipv4_address": "0.0.0.0"},
            ]
        }
    )
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)
    await manager.async_update_devices()
    assert DEVICE_RDNS_HOSTNAME not in manager.devices["11:22:33:44:55:66"]


def test_device_manager_get_device(hass) -> None:
    api = AsyncMock()
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)
    manager.devices["AA:BB:CC:DD:EE:FF"] = {"hostname": "test"}
    assert manager.get_device("aa:bb:cc:dd:ee:ff")["hostname"] == "test"
    assert manager.get_device("missing") is None
    assert manager.signal_device_update.endswith(ENTRY_ID)
    assert manager.signal_device_new.endswith(ENTRY_ID)


def test_device_manager_clear(hass) -> None:
    api = AsyncMock()
    manager = FortiGateDeviceManager(hass, ENTRY_ID, api)
    manager.devices["AA:BB:CC:DD:EE:FF"] = {"hostname": "test"}
    manager._rdns_cache["192.168.1.51"] = "host.local"
    manager.clear()
    assert manager.devices == {}
    assert manager.get_device("AA:BB:CC:DD:EE:FF") is None
