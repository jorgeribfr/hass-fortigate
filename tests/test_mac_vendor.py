"""Tests for MAC OUI vendor enrichment."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import custom_components.fortigate.mac_vendor as mac_vendor


@pytest.fixture(autouse=True)
def reset_mac_vendor_state() -> None:
    mac_vendor._mac_vendors_loaded = False
    yield
    mac_vendor._mac_vendors_loaded = False


async def test_async_load_mac_vendors_skips_when_aiooui_missing(hass) -> None:
    original_import = __import__

    def fake_import(name, *args, **kwargs):  # noqa: ANN001
        if name == "aiooui":
            raise ImportError("no aiooui")
        return original_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=fake_import):
        await mac_vendor.async_load_mac_vendors(hass)
    assert mac_vendor._mac_vendors_loaded is True


async def test_async_load_mac_vendors_loads_database(hass) -> None:
    aiooui = MagicMock()
    aiooui.is_loaded.return_value = False
    aiooui.async_load = AsyncMock()
    with patch.dict("sys.modules", {"aiooui": aiooui}):
        await mac_vendor.async_load_mac_vendors(hass)
    aiooui.async_load.assert_awaited_once()
    assert mac_vendor._mac_vendors_loaded is True


async def test_async_load_mac_vendors_handles_os_error(hass) -> None:
    aiooui = MagicMock()
    aiooui.is_loaded.return_value = False
    aiooui.async_load = AsyncMock(side_effect=OSError("missing file"))
    with patch.dict("sys.modules", {"aiooui": aiooui}):
        await mac_vendor.async_load_mac_vendors(hass)
    assert mac_vendor._mac_vendors_loaded is True


def test_lookup_mac_vendor_import_error() -> None:
    original_import = __import__

    def fake_import(name, *args, **kwargs):  # noqa: ANN001
        if name == "aiooui":
            raise ImportError("no aiooui")
        return original_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=fake_import):
        assert mac_vendor.lookup_mac_vendor("00:11:22:33:44:55") is None


def test_lookup_mac_vendor_returns_none_when_unloaded() -> None:
    aiooui = MagicMock()
    aiooui.is_loaded.return_value = False
    with patch.dict("sys.modules", {"aiooui": aiooui}):
        assert mac_vendor.lookup_mac_vendor("00:11:22:33:44:55") is None


def test_lookup_mac_vendor_returns_cleaned_name() -> None:
    aiooui = MagicMock()
    aiooui.is_loaded.return_value = True
    aiooui.get_vendor.return_value = "  Intel Corporate  "
    with patch.dict("sys.modules", {"aiooui": aiooui}):
        assert mac_vendor.lookup_mac_vendor("00:11:22:33:44:55") == "Intel Corporate"
    aiooui.get_vendor.assert_called_once()


def test_lookup_mac_vendor_empty_vendor_string() -> None:
    aiooui = MagicMock()
    aiooui.is_loaded.return_value = True
    aiooui.get_vendor.return_value = "   "
    with patch.dict("sys.modules", {"aiooui": aiooui}):
        assert mac_vendor.lookup_mac_vendor("00:11:22:33:44:55") is None