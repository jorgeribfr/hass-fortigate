"""Tests for FortiGate helper functions."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.helpers import device_registry as dr

from custom_components.fortigate.const import DEVICE_MAC_VENDOR

from custom_components.fortigate.helpers import (
    aggregate_device_activity,
    build_device_tracker_attributes,
    device_is_shared_across_config_entries,
    devices_for_config_entry,
    format_firmware,
    hub_device_id,
    via_hub_device_info,
    fortiview_activity_rows,
    format_interface_label,
    get_device_display_name,
    get_device_mac,
    get_device_model,
    get_resolved_vendor,
    get_resource_current,
    normalize_sdwan_health_results,
    parse_sdwan_health_is_on,
    slugify,
    summarize_other_macs,
)


def test_get_device_mac_direct_fields() -> None:
    assert get_device_mac({"mac": "aa:bb:cc:dd:ee:ff"}) == "AA:BB:CC:DD:EE:FF"
    assert get_device_mac({"master_mac": "11:22:33:44:55:66"}) == "11:22:33:44:55:66"


def test_get_device_mac_other_macs() -> None:
    device = {
        "other_macs": [
            {"mac": "00:00:00:00:00:01"},
            {"is_master_device": True, "mac": "00:00:00:00:00:02"},
        ]
    }
    assert get_device_mac(device) == "00:00:00:00:00:02"


def test_get_device_mac_missing() -> None:
    assert get_device_mac({}) is None
    assert get_device_mac({"other_macs": ["invalid"]}) is None


def test_get_resource_current() -> None:
    resources = {"cpu": [{"current": 12.5}]}
    assert get_resource_current(resources, "cpu") == 12.5
    assert get_resource_current(resources, "missing") is None
    assert get_resource_current({"cpu": []}, "cpu") is None
    assert get_resource_current({"cpu": ["bad"]}, "cpu") is None
    assert get_resource_current({"cpu": [{}]}, "cpu") is None


def test_devices_for_config_entry(hass, mock_config_entry) -> None:
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={("fortigate", "helper-device")},
        name="helper",
    )
    found = devices_for_config_entry(registry, mock_config_entry.entry_id)
    assert any(item.id == device.id for item in found)


def test_device_is_shared_across_config_entries() -> None:
    assert device_is_shared_across_config_entries(
        SimpleNamespace(config_entry_id="entry-a")
    ) is False
    assert device_is_shared_across_config_entries(
        SimpleNamespace(config_entries={"a", "b"})
    ) is True
    assert device_is_shared_across_config_entries(
        SimpleNamespace(config_entries={"a"})
    ) is False
    assert device_is_shared_across_config_entries(SimpleNamespace()) is False


def test_fortiview_activity_rows() -> None:
    assert fortiview_activity_rows({"details": [{"srcmac": "aa"}, "bad"]}) == [{"srcmac": "aa"}]
    assert fortiview_activity_rows({"details": "bad"}) == []
    assert fortiview_activity_rows([{"srcmac": "bb"}, "bad"]) == [{"srcmac": "bb"}]
    assert fortiview_activity_rows(None) == []


def test_aggregate_device_activity() -> None:
    activity = aggregate_device_activity(
        {
            "details": [
                {
                    "srcmac": "00:11:22:33:44:55",
                    "srcaddr": "192.168.1.50",
                    "resolved": "laptop",
                    "srcintf": "port1",
                    "sessions": 2,
                    "sentbyte": 10,
                    "rcvdbyte": 20,
                    "tx_bandwidth": 5,
                    "rx_bandwidth": 7,
                    "apps": [{"name": "HTTPS", "count": 2}, {"name": "DNS"}, "bad"],
                },
                {
                    "srcmac": "00:11:22:33:44:55",
                    "saddr": "192.168.1.50",
                    "tx_bandwidth": "bad",
                    "apps": [{"name": "HTTPS", "count": 1}],
                },
                {"srcaddr": "1.1.1.1"},
            ]
        }
    )
    metrics = activity["00:11:22:33:44:55"]
    assert metrics["sessions"] == 3
    assert metrics["bandwidth"] == 12
    assert metrics["resolved"] == "laptop"
    assert metrics["apps"][0] == {"name": "HTTPS", "count": 3}


def test_via_hub_device_info_legacy_and_missing_hub(hass, mock_config_entry) -> None:
    assert via_hub_device_info(hass, mock_config_entry.entry_id, None) == {}
    assert hub_device_id(hass, mock_config_entry.entry_id, None) is None
    legacy = via_hub_device_info(
        hass, mock_config_entry.entry_id, mock_config_entry.unique_id
    )
    assert legacy == {"via_device": ("fortigate", mock_config_entry.unique_id)}


def test_via_hub_device_info_uses_via_device_id(hass, mock_config_entry) -> None:
    registry = dr.async_get(hass)
    hub = registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={("fortigate", mock_config_entry.unique_id)},
        name="FortiGate HOME",
    )
    with patch(
        "custom_components.fortigate.helpers.device_info_supports_via_device_id",
        return_value=True,
    ):
        assert via_hub_device_info(
            hass, mock_config_entry.entry_id, mock_config_entry.unique_id
        ) == {"via_device_id": hub.id}
        assert via_hub_device_info(hass, mock_config_entry.entry_id, "missing") == {}


def test_format_firmware() -> None:
    assert format_firmware({"version": "8.0.0", "build": 167}) == "8.0.0 build 167"
    assert format_firmware({"version": "8.0.0"}) == "8.0.0"
    assert format_firmware({}) is None


def test_get_device_display_name() -> None:
    mac = "00:11:22:33:44:55"
    assert get_device_display_name({"hostname": "pc-1"}, mac) == "pc-1"
    assert get_device_display_name({"rdns_hostname": "rdns.local"}, mac) == "rdns.local"
    assert (
        get_device_display_name({"os_name": "Windows", "ipv4_address": "10.0.0.5"}, mac)
        == "Windows (10.0.0.5)"
    )
    assert (
        get_device_display_name({"hardware_vendor": "Dell", "ipv4_address": "10.0.0.6"}, mac)
        == "Dell (10.0.0.6)"
    )
    assert get_device_display_name({"hardware_vendor": "Dell"}, mac) == "Dell 33:44:55"
    assert (
        get_device_display_name({"hardware_type": "Switch", "ipv4_address": "10.0.0.7"}, mac)
        == "Switch (10.0.0.7)"
    )
    assert get_device_display_name({"hardware_type": "Switch"}, mac) == "Switch 33:44:55"
    assert get_device_display_name({"hardware_type": "unknown", "device_type": "IoT"}, mac) == "IoT 33:44:55"
    assert get_device_display_name({"ipv4_address": "10.0.0.8"}, mac) == "Device 10.0.0.8"
    assert get_device_display_name({}, mac) == mac
    assert (
        get_device_display_name({DEVICE_MAC_VENDOR: "Intel", "ipv4_address": "10.0.0.9"}, mac)
        == "Intel (10.0.0.9)"
    )


def test_get_resolved_vendor() -> None:
    assert get_resolved_vendor({"hardware_vendor": "Dell"}) == "Dell"
    assert get_resolved_vendor({DEVICE_MAC_VENDOR: "Intel"}) == "Intel"
    assert get_resolved_vendor({"hardware_vendor": "unknown"}) is None
    assert get_resolved_vendor({}) is None


def test_get_device_model() -> None:
    assert get_device_model({"hardware_type": "Laptop"}) == "Laptop"
    assert get_device_model({"device_type": "Phone"}) == "Phone"
    assert get_device_model({"hardware_family": "iPhone"}) == "iPhone"
    assert get_device_model({}) is None


def test_summarize_other_macs() -> None:
    assert summarize_other_macs({"other_macs": [{"mac": "aa:bb:cc:dd:ee:01"}]}) == [
        "AA:BB:CC:DD:EE:01"
    ]
    assert summarize_other_macs({"other_macs": ["bb:cc:dd:ee:ff:00"]}) == ["BB:CC:DD:EE:FF:00"]
    assert summarize_other_macs({}) is None


def test_build_device_tracker_attributes() -> None:
    mac = "00:11:22:33:44:55"
    attrs = build_device_tracker_attributes(
        {
            "vdom": "HOME",
            DEVICE_MAC_VENDOR: "Acme",
            "hardware_type": "Switch",
            "interface": "port1",
            "is_wireless": True,
            "other_macs": [{"mac": "00:00:00:00:00:02"}],
        },
        mac,
    )
    assert attrs["vendor"] == "Acme"
    assert attrs["mac"] == mac
    assert attrs["interface"] == "port1"
    assert attrs["is_wireless"] is True
    assert attrs["other_macs"] == ["00:00:00:00:00:02"]


def test_slugify() -> None:
    assert slugify("Cloudflare IPV6") == "cloudflare_ipv6"
    assert slugify("---") == "unknown"
    assert slugify("  hello world!! ") == "hello_world"


def test_format_interface_label() -> None:
    monitor = {"alias": "LAN", "link": True, "ip": "192.168.1.1"}
    cmdb = {"description": "Primary", "type": "physical", "role": "lan"}
    label = format_interface_label("port1", monitor, cmdb)
    assert label.startswith("port1 (")
    assert "LAN" in label
    assert "Primary" in label
    assert "link up" in label

    down = format_interface_label("down0", {"link": False}, {"ip": "0.0.0.0"})
    assert "link down" in down

    cmdb_ip = format_interface_label("wan1", {"link": True}, {"ip": "10.0.0.1 255.255.255.0"})
    assert "10.0.0.1" in cmdb_ip


def test_parse_sdwan_health_is_on() -> None:
    assert parse_sdwan_health_is_on({"status": "up"}) is True
    assert parse_sdwan_health_is_on({"status": True}) is True
    assert parse_sdwan_health_is_on({"status": 1}) is True
    assert parse_sdwan_health_is_on({"status": 0}) is False
    assert parse_sdwan_health_is_on({"state": "alive"}) is True
    assert parse_sdwan_health_is_on({"link": "up"}) is True
    assert parse_sdwan_health_is_on({"status": "dead"}) is False
    assert parse_sdwan_health_is_on({"state": "fail"}) is False
    assert parse_sdwan_health_is_on({}) is None
    assert parse_sdwan_health_is_on({"status": "unexpected"}) is None
    assert parse_sdwan_health_is_on({"members": "bad"}) is None
    assert parse_sdwan_health_is_on({"members": [{"state": "alive"}]}) is True
    assert parse_sdwan_health_is_on({"members": [{"state": "dead"}]}) is False
    assert parse_sdwan_health_is_on({"members": [{"state": "dead"}, {"state": "alive"}]}) is True
    assert parse_sdwan_health_is_on({"members": ["bad", {}]}) is None
    assert parse_sdwan_health_is_on(
        {"name": "Cloudflare", "agg0.100": {"status": "up"}, "agg0.200": {"status": "up"}}
    ) is True
    assert parse_sdwan_health_is_on(
        {"name": "Cloudflare IPV6", "agg0.100": {"status": "down"}, "agg0.200": {"status": "down"}}
    ) is False
    assert parse_sdwan_health_is_on(
        {
            "name": "Cloudflare",
            "members": {"agg0.100": {"status": "up"}, "agg0.200": {"status": "down"}},
        }
    ) is True
    assert parse_sdwan_health_is_on({"name": "empty", "foo": {"bar": 1}}) is None
    assert parse_sdwan_health_is_on({"name": "latency-only", "wan1": {"latency": 1.0}}) is None
    assert parse_sdwan_health_is_on({"members": {"1": "alive"}}) is None


def test_normalize_sdwan_health_results() -> None:
    assert normalize_sdwan_health_results([{"name": "sla1"}, "bad"]) == [{"name": "sla1"}]
    assert normalize_sdwan_health_results(None) == []
    assert normalize_sdwan_health_results({"wan1": {"status": "up"}}) == [
        {"name": "wan1", "status": "up"}
    ]
    assert normalize_sdwan_health_results(
        {"sla": {"members": [{"state": "alive"}]}}
    ) == [{"name": "sla", "members": [{"state": "alive"}]}]
    assert normalize_sdwan_health_results({"ignored": "value"}) == []
    assert normalize_sdwan_health_results({}) == []

    mapped = normalize_sdwan_health_results(
        {
            "Cloudflare": {
                "agg0.100": {"status": "up", "latency": 2.8, "packet_loss": 0.0},
                "agg0.200": {"status": "up", "latency": 32.2, "packet_loss": 1.0},
            },
            "Cloudflare IPV6": {
                "agg0.100": {"status": "up"},
                "agg0.200": {"status": "down"},
            },
        }
    )
    cloudflare = next(item for item in mapped if item["name"] == "Cloudflare")
    assert parse_sdwan_health_is_on(cloudflare) is True
    ipv6 = next(item for item in mapped if item["name"] == "Cloudflare IPV6")
    assert parse_sdwan_health_is_on(ipv6) is True

    mixed = normalize_sdwan_health_results(
        {"Cloudflare": {"agg0.100": {"status": "up"}, "sla_id": 1}}
    )
    assert mixed[0]["name"] == "Cloudflare"
    assert mixed[0]["sla_id"] == 1
    assert parse_sdwan_health_is_on(mixed[0]) is True

    listed = normalize_sdwan_health_results(
        {"Cloudflare": [{"interface": "wan1", "state": "alive"}, "bad"]}
    )
    assert listed[0]["members"] == [{"interface": "wan1", "state": "alive"}]
    assert normalize_sdwan_health_results({"empty": []}) == []
    assert normalize_sdwan_health_results({"empty": {}}) == [{"name": "empty"}]
