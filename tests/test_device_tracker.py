"""Tests for FortiGate device tracker platform."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send

from custom_components.fortigate.const import (
    DOMAIN,
    SIGNAL_DEVICE_NEW,
    SIGNAL_DEVICE_UPDATE,
    SIGNAL_DEVICES_CLEARED,
)
from custom_components.fortigate.device_tracker import FortiGateDeviceTracker, async_setup_entry
from custom_components.fortigate.device_manager import FortiGateDeviceManager


async def test_device_tracker_setup_skips_when_tracking_disabled(
    hass, mock_config_entry
) -> None:
    added = []

    def _add(entities, update_before_add=False):  # noqa: ANN001
        added.extend(entities)

    await async_setup_entry(hass, mock_config_entry, _add)
    assert added == []


async def test_device_tracker_setup_and_update(hass, mock_config_entry) -> None:
    api = AsyncMock()
    manager = FortiGateDeviceManager(hass, mock_config_entry.entry_id, api)
    manager.devices = {
        "00:11:22:33:44:55": {
            "hostname": "laptop-1",
            "ipv4_address": "192.168.1.50",
            "is_online": True,
            "hardware_family": "laptop",
            "hardware_vendor": "Dell",
            "hardware_type": "Computer",
            "vdom": "HOME",
        }
    }
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][mock_config_entry.entry_id] = {"device_manager": manager}

    added = []

    def _add(entities, update_before_add=False):  # noqa: ANN001
        added.extend(entities)

    await async_setup_entry(hass, mock_config_entry, _add)
    assert len(added) == 1
    tracker = added[0]
    assert tracker.name == "laptop-1"
    assert tracker.hostname == "laptop-1"
    assert tracker.mac_address == dr.format_mac("00:11:22:33:44:55")
    assert tracker.unique_id == tracker.mac_address
    assert tracker.ip_address == "192.168.1.50"
    assert tracker.is_connected is True
    # ScannerEntity.device_info is None on purpose: MAC matching against
    # UniFi/Aerohive/etc. is handled by the device tracker base class.
    assert tracker.device_info is None

    manager.devices["00:11:22:33:44:55"]["is_online"] = False
    manager.devices["00:11:22:33:44:55"]["hardware_family"] = "android"
    tracker.hass = hass
    await tracker.async_added_to_hass()
    async_dispatcher_send(hass, SIGNAL_DEVICE_UPDATE.format(entry_id=mock_config_entry.entry_id))
    await hass.async_block_till_done()
    assert tracker.is_connected is False
    assert tracker.icon == "mdi:android"


async def test_device_tracker_adds_new_devices_on_signal(hass, mock_config_entry) -> None:
    api = AsyncMock()
    manager = FortiGateDeviceManager(hass, mock_config_entry.entry_id, api)
    manager.devices = {}
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][mock_config_entry.entry_id] = {"device_manager": manager}

    added = []

    def _add(entities, update_before_add=False):  # noqa: ANN001
        added.extend(entities)

    await async_setup_entry(hass, mock_config_entry, _add)
    manager.devices["AA:BB:CC:DD:EE:FF"] = {
        "mac": "AA:BB:CC:DD:EE:FF",
        "hardware_vendor": "Apple",
        "ipv4_address": "192.168.1.51",
        "is_online": True,
        "hardware_family": "iphone",
    }
    async_dispatcher_send(hass, SIGNAL_DEVICE_NEW.format(entry_id=mock_config_entry.entry_id))
    await hass.async_block_till_done()
    assert len(added) == 1
    assert isinstance(added[0], FortiGateDeviceTracker)


async def test_device_tracker_skips_already_tracked(hass, mock_config_entry) -> None:
    api = AsyncMock()
    manager = FortiGateDeviceManager(hass, mock_config_entry.entry_id, api)
    manager.devices = {
        "00:11:22:33:44:55": {
            "hostname": "laptop-1",
            "ipv4_address": "192.168.1.50",
            "is_online": True,
        }
    }
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][mock_config_entry.entry_id] = {"device_manager": manager}

    added = []

    def _add(entities, update_before_add=False):  # noqa: ANN001
        added.extend(entities)

    await async_setup_entry(hass, mock_config_entry, _add)
    assert len(added) == 1
    async_dispatcher_send(hass, SIGNAL_DEVICE_NEW.format(entry_id=mock_config_entry.entry_id))
    await hass.async_block_till_done()
    assert len(added) == 1

    async_dispatcher_send(
        hass, SIGNAL_DEVICES_CLEARED.format(entry_id=mock_config_entry.entry_id)
    )
    await hass.async_block_till_done()
    async_dispatcher_send(hass, SIGNAL_DEVICE_NEW.format(entry_id=mock_config_entry.entry_id))
    await hass.async_block_till_done()
    assert len(added) == 2


def test_device_tracker_mac_identity(mock_config_entry) -> None:
    manager = AsyncMock()
    tracker = FortiGateDeviceTracker(
        mock_config_entry,
        manager,
        "AA:BB:CC:DD:EE:FF",
        {
            "rdns_hostname": "iphone.local",
            "ipv4_address": "192.168.1.51",
            "is_online": True,
        },
    )
    assert tracker.mac_address == "aa:bb:cc:dd:ee:ff"
    assert tracker.unique_id == "aa:bb:cc:dd:ee:ff"
    assert tracker.hostname == "iphone.local"
    assert tracker.name == "iphone.local"
    assert tracker.device_info is None


def test_device_tracker_unknown_icon(mock_config_entry) -> None:
    manager = AsyncMock()
    manager.get_device.return_value = None
    tracker = FortiGateDeviceTracker(
        mock_config_entry,
        manager,
        "00:00:00:00:00:01",
        {"ipv4_address": "10.0.0.1", "is_online": True},
    )
    assert tracker.icon == "mdi:lan-connect"
