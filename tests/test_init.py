"""Tests for FortiGate integration setup and unload."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from datetime import timedelta

import pytest
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.fortigate import (
    PLATFORMS,
    _cleanup_unnamed_devices,
    _device_tracking_enabled,
    _entry_option,
    async_remove_config_entry_device,
    async_unload_entry,
)
from custom_components.fortigate.const import (
    CONF_DEVICE_SCAN_INTERVAL,
    CONF_DEVICE_TRACKING,
    CONF_STATS_INTERVAL,
    DOMAIN,
)
from tests.common import ENTRY_DATA


async def test_setup_and_unload_entry(hass, mock_config_entry, mock_api, mock_dns) -> None:
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.entry_id in hass.data[DOMAIN]
    assert hass.states.async_entity_ids("sensor")
    assert hass.data[DOMAIN][mock_config_entry.entry_id]["device_manager"] is not None
    trackers = [
        entity
        for entity in er.async_get(hass).entities.values()
        if entity.domain == "device_tracker" and entity.config_entry_id == mock_config_entry.entry_id
    ]
    assert trackers

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert DOMAIN not in hass.data


async def test_setup_without_device_tracking(hass, mock_api, mock_dns) -> None:
    entry = MockConfigEntry(
        domain="fortigate",
        data={**ENTRY_DATA, CONF_DEVICE_TRACKING: False},
        entry_id="no_track_entry",
        unique_id="FG100_NO_TRACK",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    stored = hass.data[DOMAIN][entry.entry_id]
    assert stored.get("device_manager") is None
    assert hass.states.async_entity_ids("sensor")
    trackers = [
        entity
        for entity in er.async_get(hass).entities.values()
        if entity.domain == "device_tracker" and entity.config_entry_id == entry.entry_id
    ]
    assert not trackers

    registry = dr.async_get(hass)
    devices = [
        device
        for device in registry.devices.values()
        if entry.entry_id in device.config_entries
    ]
    assert len(devices) == 1
    assert devices[0].name == "FortiGate HOME"

    await hass.config_entries.async_unload(entry.entry_id)


async def test_unload_without_domain_data(hass, mock_config_entry) -> None:
    """Unload must tolerate setup never storing domain data."""
    with patch.object(
        hass.config_entries,
        "async_unload_platforms",
        new=AsyncMock(return_value=True),
    ):
        assert await async_unload_entry(hass, mock_config_entry) is True
    assert DOMAIN not in hass.data


async def test_setup_entry_non_dict_status_results(hass, api_responses, mock_dns) -> None:
    responses = dict(api_responses)

    async def async_get(path, params=None):  # noqa: ANN001
        if path == "monitor/system/status":
            return {"serial": "FG100", "version": "8.0.0", "build": 1, "results": ["bad"]}
        return responses[path]

    entry = MockConfigEntry(
        domain="fortigate",
        data=ENTRY_DATA.copy(),
        entry_id="other_entry",
        unique_id="FG100_HOME2",
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.fortigate.api.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=async_get),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        await hass.config_entries.async_unload(entry.entry_id)


async def test_entry_option_prefers_options(hass) -> None:
    entry = MockConfigEntry(
        domain="fortigate",
        data={CONF_STATS_INTERVAL: 60},
        options={CONF_STATS_INTERVAL: 120},
        entry_id="opt_entry",
        unique_id="opt",
    )
    entry.add_to_hass(hass)
    assert _entry_option(entry, CONF_STATS_INTERVAL, 30) == 120
    assert _entry_option(entry, CONF_DEVICE_SCAN_INTERVAL, 30) == 30
    assert _device_tracking_enabled(entry) is True


async def test_device_tracking_option_overrides_data(hass) -> None:
    entry = MockConfigEntry(
        domain="fortigate",
        data={CONF_DEVICE_TRACKING: True},
        options={CONF_DEVICE_TRACKING: False},
        entry_id="track_opt_entry",
        unique_id="track_opt",
    )
    entry.add_to_hass(hass)
    assert _device_tracking_enabled(entry) is False


async def test_update_listener_reloads(hass, mock_config_entry, mock_api, mock_dns) -> None:
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock()) as reload:
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()
        for listener in mock_config_entry.update_listeners:
            await listener(hass, mock_config_entry)
        reload.assert_awaited_with(mock_config_entry.entry_id)


async def test_device_scan_interval_callback(hass, mock_api, mock_dns) -> None:
    entry = MockConfigEntry(
        domain="fortigate",
        data=ENTRY_DATA.copy(),
        entry_id="interval_entry",
        unique_id="FG100_INTERVAL",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    device_manager = hass.data[DOMAIN][entry.entry_id]["device_manager"]
    with patch.object(device_manager, "async_update_devices", new=AsyncMock()) as update:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
        await hass.async_block_till_done()
        update.assert_awaited()

    await hass.config_entries.async_unload(entry.entry_id)


async def test_unload_failure_keeps_data(hass, mock_config_entry, mock_api, mock_dns) -> None:
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    with patch.object(
        hass.config_entries,
        "async_unload_platforms",
        new=AsyncMock(return_value=False),
    ):
        assert await async_unload_entry(hass, mock_config_entry) is False
    assert mock_config_entry.entry_id in hass.data[DOMAIN]
    await hass.config_entries.async_unload(mock_config_entry.entry_id)


def test_platforms_constant() -> None:
    assert len(PLATFORMS) == 3


async def test_cleanup_unnamed_devices(hass, mock_config_entry) -> None:
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={("fortigate", "tmp-orphan")},
    )
    registry.async_update_device(device.id, new_identifiers=set())
    assert _cleanup_unnamed_devices(hass, mock_config_entry) == 1
    assert registry.async_get(device.id) is None


async def test_cleanup_keeps_named_and_identified_devices(hass, mock_config_entry) -> None:
    registry = dr.async_get(hass)
    other = MockConfigEntry(domain="fortigate", data=ENTRY_DATA.copy(), entry_id="other_entry")
    other.add_to_hass(hass)
    other_device = registry.async_get_or_create(
        config_entry_id=other.entry_id,
        identifiers={("fortigate", "other-orphan")},
    )
    hub = registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={("fortigate", "FG100FTK20024742_HOME")},
        name="FortiGate HOME",
    )
    named = registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={("fortigate", "device_mac")},
        name="pepper",
    )
    named_orphan = registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={("fortigate", "named-orphan")},
        name="still named",
    )
    registry.async_update_device(named_orphan.id, new_identifiers=set())
    assert _cleanup_unnamed_devices(hass, mock_config_entry) == 0
    assert registry.async_get(hub.id) is not None
    assert registry.async_get(named.id) is not None
    assert registry.async_get(other_device.id) is not None
    assert registry.async_get(named_orphan.id) is not None


async def test_async_remove_config_entry_device_rules() -> None:
    hub = SimpleNamespace(
        identifiers={("fortigate", "FG100FTK20024742_HOME")},
        connections=set(),
        via_device_id=None,
    )
    unnamed = SimpleNamespace(identifiers=set(), connections=set(), via_device_id=None)
    tracker = SimpleNamespace(
        identifiers={("fortigate", "x_device_mac")},
        connections=set(),
        via_device_id="hubid",
    )
    assert await async_remove_config_entry_device(None, None, hub) is False
    assert await async_remove_config_entry_device(None, None, unnamed) is True
    assert await async_remove_config_entry_device(None, None, tracker) is True
