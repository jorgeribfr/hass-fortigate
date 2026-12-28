"""Tests for FortiGate device tracker platform."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.device_tracker import ScannerEntity
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send

from custom_components.fortigate.const import (
    DOMAIN,
    SIGNAL_DEVICE_NEW,
    SIGNAL_DEVICE_UPDATE,
    SIGNAL_DEVICES_CLEARED,
)
from custom_components.fortigate.device_tracker import (
    FortiGateDeviceTracker,
    _device_info_value,
    async_setup_entry,
)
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
    assert tracker._attr_name is None
    assert tracker.has_entity_name is True
    assert _device_info_value(tracker._attr_device_info, "name") == "laptop-1"
    assert tracker.hostname == "laptop-1"
    assert tracker.mac_address == dr.format_mac("00:11:22:33:44:55")
    assert tracker.unique_id == tracker.mac_address
    assert tracker.ip_address == "192.168.1.50"
    assert tracker.is_connected is True
    assert _device_info_value(tracker._attr_device_info, "connections") == {
        (dr.CONNECTION_NETWORK_MAC, dr.format_mac("00:11:22:33:44:55"))
    }
    assert _device_info_value(tracker._attr_device_info, "via_device") == (
        "fortigate",
        mock_config_entry.unique_id,
    )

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


def test_device_info_value_reads_dataclass_attributes() -> None:
    class _Info:
        name = "client"
        connections = {(dr.CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:ff")}

    assert _device_info_value(_Info(), "name") == "client"
    assert _device_info_value(None, "name") is None


def test_device_tracker_device_info_without_config_unique_id(hass) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain="fortigate",
        data={},
        entry_id="no_uid_entry",
        unique_id=None,
    )
    entry.add_to_hass(hass)
    manager = AsyncMock()
    tracker = FortiGateDeviceTracker(
        entry,
        manager,
        "00:11:22:33:44:55",
        {"hostname": "guest", "is_online": True},
    )
    assert _device_info_value(tracker._attr_device_info, "via_device") is None


def test_device_tracker_sync_device_registry_name(hass, mock_config_entry) -> None:
    manager = AsyncMock()
    tracker = FortiGateDeviceTracker(
        mock_config_entry,
        manager,
        "00:11:22:33:44:55",
        {"hostname": "old-name", "is_online": True},
    )
    tracker.hass = hass
    device_reg = dr.async_get(hass)
    device_entry = device_reg.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, dr.format_mac("00:11:22:33:44:55"))},
        name="old-name",
    )
    object.__setattr__(
        tracker,
        "registry_entry",
        type("Entry", (), {"device_id": device_entry.id})(),
    )

    tracker._sync_device_registry("old-name", tracker._device)
    tracker._sync_device_registry("new-name", tracker._device)
    assert device_reg.async_get(device_entry.id).name == "new-name"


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
    assert _device_info_value(tracker._attr_device_info, "name") == "iphone.local"
    assert (dr.CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:ff") in _device_info_value(
        tracker._attr_device_info, "connections"
    )


async def test_device_tracker_async_added_to_hass_calls_super(hass, mock_config_entry) -> None:
    manager = AsyncMock()
    tracker = FortiGateDeviceTracker(
        mock_config_entry,
        manager,
        "00:11:22:33:44:55",
        {"is_online": True, "ipv4_address": "192.168.1.50"},
    )
    tracker.hass = hass

    with patch.object(
        ScannerEntity,
        "async_added_to_hass",
        new=AsyncMock(),
    ) as mock_super:
        await tracker.async_added_to_hass()
        mock_super.assert_awaited_once()


def test_device_tracker_coerces_ip_address(mock_config_entry) -> None:
    manager = AsyncMock()
    tracker = FortiGateDeviceTracker(
        mock_config_entry,
        manager,
        "00:11:22:33:44:55",
        {"ipv4_address": 3232235786, "is_online": True},
    )
    assert tracker.ip_address == "3232235786"


def test_device_tracker_updates_ip_after_cached_read(mock_config_entry) -> None:
    manager = AsyncMock()
    tracker = FortiGateDeviceTracker(
        mock_config_entry,
        manager,
        "00:11:22:33:44:55",
        {"ipv4_address": "192.168.1.50", "is_online": True},
    )
    assert tracker.ip_address == "192.168.1.50"
    tracker._apply_device({"ipv4_address": "192.168.1.60", "is_online": True})
    assert tracker.ip_address == "192.168.1.60"


async def test_device_tracker_marks_offline_when_removed_from_inventory(
    hass, mock_config_entry
) -> None:
    manager = AsyncMock()
    manager.get_device = lambda _mac: None
    tracker = FortiGateDeviceTracker(
        mock_config_entry,
        manager,
        "00:11:22:33:44:55",
        {"is_online": True},
    )
    tracker.hass = hass
    await tracker.async_added_to_hass()
    assert tracker.is_connected is True
    async_dispatcher_send(hass, SIGNAL_DEVICE_UPDATE.format(entry_id=mock_config_entry.entry_id))
    await hass.async_block_till_done()
    assert tracker.is_connected is False


def test_device_tracker_uses_mac_vendor_for_registry_and_attributes(mock_config_entry) -> None:
    from custom_components.fortigate.const import DEVICE_MAC_VENDOR

    manager = AsyncMock()
    tracker = FortiGateDeviceTracker(
        mock_config_entry,
        manager,
        "00:11:22:33:44:55",
        {
            DEVICE_MAC_VENDOR: "Intel Corporate",
            "hardware_type": "Laptop",
            "ipv4_address": "192.168.1.80",
            "is_online": True,
        },
    )
    assert _device_info_value(tracker._attr_device_info, "manufacturer") == "Intel Corporate"
    assert _device_info_value(tracker._attr_device_info, "model") == "Laptop"
    assert tracker.extra_state_attributes.get("vendor") == "Intel Corporate"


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
