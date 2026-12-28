"""Helpers for FortiGate integration."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DEVICE_MAC_VENDOR, DOMAIN, UNROUTABLE_IPV4

_DEVICE_TRACKER_PASSTHROUGH_KEYS = (
    "ipv6_address",
    "interface",
    "vlan_id",
    "ssid",
    "dhcp_lease_expiry",
    "dhcp_lease_expire",
    "first_seen",
    "confidence",
    "is_wireless",
    "is_guest",
    "device_type",
    "master_mac",
)

_HEALTHY_SDWAN_STATES = frozenset({"up", "pass", "alive", "ok", "true", "good"})
_UNHEALTHY_SDWAN_STATES = frozenset(
    {"down", "fail", "dead", "false", "error", "offline", "inactive"}
)
_SDWAN_MEMBER_HINT_KEYS = frozenset(
    {"status", "state", "link", "latency", "packet_loss", "jitter"}
)
_SDWAN_CHECK_META_KEYS = frozenset({"name", "health-check", "sla_id", "members"})
_SDWAN_DIRECT_STATUS_KEYS = frozenset({"status", "state", "link"})


def _sdwan_status_from_fields(item: dict[str, Any]) -> bool | None:
    """Parse one SD-WAN health payload fragment into on/off/unknown."""
    status = item.get("status")
    if isinstance(status, bool):
        return status
    if isinstance(status, (int, float)):
        return status > 0
    status_text = str(
        status or item.get("state") or item.get("link") or ""
    ).lower().strip()
    if not status_text:
        return None
    if status_text in _HEALTHY_SDWAN_STATES:
        return True
    if status_text in _UNHEALTHY_SDWAN_STATES:
        return False
    return None


def _is_sdwan_member_payload(item: dict[str, Any]) -> bool:
    return any(key in item for key in _SDWAN_MEMBER_HINT_KEYS)


def _iter_sdwan_member_payloads(check: dict[str, Any]) -> list[dict[str, Any]]:
    members = check.get("members")
    if isinstance(members, list):
        return [item for item in members if isinstance(item, dict)]
    if isinstance(members, dict):
        return [item for item in members.values() if isinstance(item, dict)]

    return [
        value
        for key, value in check.items()
        if key not in _SDWAN_CHECK_META_KEYS
        and isinstance(value, dict)
        and _is_sdwan_member_payload(value)
    ]


def parse_sdwan_health_is_on(check: dict[str, Any]) -> bool | None:
    """Return health-check pass/fail across FortiOS SD-WAN payload shapes."""
    direct = _sdwan_status_from_fields(check)
    if direct is not None:
        return direct

    member_states = [
        _sdwan_status_from_fields(member)
        for member in _iter_sdwan_member_payloads(check)
    ]
    known = [state for state in member_states if state is not None]
    if not known:
        return None
    return any(known)


def _normalize_sdwan_dict_entry(name: str, value: dict[str, Any]) -> dict[str, Any]:
    """Normalize one health-check dict into a named check with optional members."""
    if any(key in value for key in _SDWAN_DIRECT_STATUS_KEYS) or "members" in value:
        return {"name": name, **value}

    members = [
        {"interface": interface, **member}
        for interface, member in value.items()
        if isinstance(member, dict) and _is_sdwan_member_payload(member)
    ]
    if members and len(members) == len(value):
        return {"name": name, "members": members}
    return {"name": name, **value}


def normalize_sdwan_health_results(results: Any) -> list[dict[str, Any]]:
    """Normalize monitor/virtual-wan/health-check results to a list of checks."""
    if isinstance(results, list):
        return [item for item in results if isinstance(item, dict)]
    if not isinstance(results, dict):
        return []

    items: list[dict[str, Any]] = []
    for name, value in results.items():
        if isinstance(value, dict):
            items.append(_normalize_sdwan_dict_entry(str(name), value))
        elif isinstance(value, list):
            members = [member for member in value if isinstance(member, dict)]
            if members:
                items.append({"name": name, "members": members})
    return items


def get_device_mac(device: dict[str, Any]) -> str | None:
    """Extract master MAC from a FortiOS device record (v7 and v8 shapes)."""
    mac = device.get("master_mac") or device.get("mac")
    if mac:
        return str(mac).upper()

    for other in device.get("other_macs", []):
        if not isinstance(other, dict):
            continue
        if other.get("is_master_device") and other.get("mac"):
            return str(other["mac"]).upper()

    return None


def get_resource_current(resources: dict[str, Any], key: str) -> float | None:
    """Read a current value from monitor/system/resource/usage results."""
    entry = resources.get(key)
    if not isinstance(entry, list) or not entry:
        return None
    first = entry[0]
    if not isinstance(first, dict):
        return None
    current = first.get("current")
    if current is None:
        return None
    return float(current)


def fortiview_activity_rows(results: Any) -> list[dict[str, Any]]:
    """Normalize FortiView realtime-statistics results to a list of rows."""
    if isinstance(results, dict):
        details = results.get("details", [])
        if isinstance(details, list):
            return [row for row in details if isinstance(row, dict)]
        return []
    if isinstance(results, list):
        return [row for row in results if isinstance(row, dict)]
    return []


def _int_metric(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def aggregate_device_activity(results: Any) -> dict[str, dict[str, Any]]:
    """Aggregate FortiView rows into per-MAC activity metrics."""
    by_mac: dict[str, dict[str, Any]] = {}
    for row in fortiview_activity_rows(results):
        mac = str(row.get("srcmac") or "").strip().upper()
        if not mac:
            continue
        current = by_mac.setdefault(
            mac,
            {
                "srcmac": mac,
                "srcaddr": None,
                "resolved": None,
                "srcintf": None,
                "sessions": 0,
                "sentbyte": 0,
                "rcvdbyte": 0,
                "tx_bandwidth": 0,
                "rx_bandwidth": 0,
                "apps": {},
            },
        )
        if "sessions" in row:
            current["sessions"] += _int_metric(row.get("sessions"))
        else:
            current["sessions"] += 1
        current["sentbyte"] += _int_metric(row.get("sentbyte"))
        current["rcvdbyte"] += _int_metric(row.get("rcvdbyte"))
        current["tx_bandwidth"] += _int_metric(row.get("tx_bandwidth"))
        current["rx_bandwidth"] += _int_metric(row.get("rx_bandwidth"))
        srcaddr = row.get("srcaddr") or row.get("saddr")
        if srcaddr:
            current["srcaddr"] = str(srcaddr)
        if row.get("resolved"):
            current["resolved"] = str(row["resolved"])
        if row.get("srcintf"):
            current["srcintf"] = str(row["srcintf"])
        apps = current["apps"]
        for app in row.get("apps") or []:
            if not isinstance(app, dict) or not app.get("name"):
                continue
            name = str(app["name"])
            apps[name] = int(apps.get(name, 0)) + _int_metric(app.get("count") or 1)
    for metrics in by_mac.values():
        ranked = sorted(metrics["apps"].items(), key=lambda item: item[1], reverse=True)
        metrics["apps"] = [{"name": name, "count": count} for name, count in ranked[:5]]
        metrics["bandwidth"] = metrics["tx_bandwidth"] + metrics["rx_bandwidth"]
    return by_mac


def device_info_supports_via_device_id() -> bool:
    """Return True when DeviceInfo accepts via_device_id (HA 2026.12+)."""
    return "via_device_id" in getattr(DeviceInfo, "__annotations__", {})


def hub_device_id(
    hass: HomeAssistant, config_entry_id: str, unique_id: str | None
) -> str | None:
    """Return the FortiGate hub device id for this config entry, if registered."""
    if not unique_id:
        return None
    registry = dr.async_get(hass)
    for device in devices_for_config_entry(registry, config_entry_id):
        if (DOMAIN, unique_id) in device.identifiers:
            return device.id
    return None


def via_hub_device_info(
    hass: HomeAssistant, config_entry_id: str, unique_id: str | None
) -> dict[str, Any]:
    """Build DeviceInfo kwargs that link a client to the FortiGate hub."""
    if not unique_id:
        return {}
    if device_info_supports_via_device_id():
        hub_id = hub_device_id(hass, config_entry_id, unique_id)
        if hub_id:
            return {"via_device_id": hub_id}
        return {}
    return {"via_device": (DOMAIN, unique_id)}


def devices_for_config_entry(
    device_reg: dr.DeviceRegistry, config_entry_id: str
) -> list[dr.DeviceEntry]:
    """Return device entries owned by a config entry (HA 2025–2027 compatible)."""
    return list(dr.async_entries_for_config_entry(device_reg, config_entry_id))


def device_is_shared_across_config_entries(device: dr.DeviceEntry) -> bool:
    """Return True when older HA still links a device to multiple config entries."""
    config_entry_id = getattr(device, "config_entry_id", None)
    if isinstance(config_entry_id, str) and config_entry_id:
        return False
    config_entries = getattr(device, "config_entries", None)
    return bool(config_entries and len(config_entries) > 1)


def format_firmware(status: dict[str, Any]) -> str | None:
    """Format FortiOS firmware version from a status payload."""
    version = status.get("version")
    build = status.get("build")
    if version and build is not None:
        return f"{version} build {build}"
    if version:
        return str(version)
    return None


def get_resolved_vendor(device: dict[str, Any]) -> str | None:
    """Return FortiGate hardware vendor or MAC OUI vendor when present."""
    for key in ("hardware_vendor", DEVICE_MAC_VENDOR):
        value = str(device.get(key) or "").strip()
        if value and value.lower() != "unknown":
            return value
    return None


def get_device_model(device: dict[str, Any]) -> str | None:
    """Return a short model/type label for the device registry."""
    for key in ("hardware_type", "device_type", "hardware_family"):
        value = str(device.get(key) or "").strip()
        if value and value.lower() != "unknown":
            return value
    return None


def summarize_other_macs(device: dict[str, Any]) -> list[str] | None:
    """List additional MAC addresses reported by FortiOS."""
    other_macs = device.get("other_macs")
    if not isinstance(other_macs, list):
        return None
    macs: list[str] = []
    for entry in other_macs:
        if isinstance(entry, dict) and entry.get("mac"):
            macs.append(str(entry["mac"]).upper())
        elif isinstance(entry, str) and entry.strip():
            macs.append(entry.strip().upper())
    return macs or None


def build_device_tracker_attributes(device: dict[str, Any], mac: str) -> dict[str, Any]:
    """Expose FortiGate client fields and resolved vendor data on device trackers."""
    mac = mac.upper()
    attributes: dict[str, Any] = {
        "mac": mac,
        "vdom": device.get("vdom"),
        "hardware_vendor": device.get("hardware_vendor"),
        DEVICE_MAC_VENDOR: device.get(DEVICE_MAC_VENDOR),
        "vendor": get_resolved_vendor(device),
        "hardware_type": device.get("hardware_type"),
        "hardware_family": device.get("hardware_family"),
        "device_type": device.get("device_type"),
        "os_name": device.get("os_name"),
        "os_version": device.get("os_version"),
        "last_seen": device.get("last_seen"),
        "online_interfaces": device.get("online_interfaces"),
        "fortigate_hostname": device.get("hostname"),
        "rdns_hostname": device.get("rdns_hostname"),
    }

    for key in _DEVICE_TRACKER_PASSTHROUGH_KEYS:
        value = device.get(key)
        if value in (None, "", []):
            continue
        attributes[key] = value

    other_macs = summarize_other_macs(device)
    if other_macs:
        attributes["other_macs"] = other_macs

    return {key: value for key, value in attributes.items() if value is not None}


def get_device_display_name(device: dict[str, Any], mac: str) -> str:
    """Build a friendly device name for HA entities and the device registry."""
    mac = mac.upper()
    hostname = str(
        device.get("hostname") or device.get("rdns_hostname") or ""
    ).strip()
    if hostname:
        return hostname

    ip = str(device.get("ipv4_address") or "").strip()
    vendor = get_resolved_vendor(device) or ""
    os_name = str(device.get("os_name") or "").strip()
    hw_type = str(device.get("hardware_type") or "").strip()
    device_type = str(device.get("device_type") or "").strip()
    mac_suffix = mac[-8:]

    if os_name and ip:
        return f"{os_name} ({ip})"
    if vendor and ip:
        return f"{vendor} ({ip})"
    if vendor:
        return f"{vendor} {mac_suffix}"
    if hw_type and hw_type.lower() != "unknown":
        return f"{hw_type} ({ip})" if ip else f"{hw_type} {mac_suffix}"
    if device_type and device_type.lower() != "unknown":
        return f"{device_type} ({ip})" if ip else f"{device_type} {mac_suffix}"
    if ip:
        return f"Device {ip}"
    return mac


def slugify(value: str) -> str:
    """Create a safe slug for entity IDs."""
    slug = value.lower().strip()
    out: list[str] = []
    for char in slug:
        if char.isalnum():
            out.append(char)
        elif out and out[-1] != "_":
            out.append("_")
    return "".join(out).strip("_") or "unknown"


def format_interface_label(
    name: str,
    monitor: dict[str, Any],
    cmdb: dict[str, Any] | None = None,
) -> str:
    """Build a human-readable interface label for config flow selectors."""
    cmdb = cmdb or {}
    details: list[str] = []

    for field in ("alias", "description"):
        value = str(monitor.get(field) or cmdb.get(field) or "").strip()
        if value and value not in details:
            details.append(value)

    iface_type = str(cmdb.get("type") or monitor.get("type") or "").strip()
    if iface_type:
        details.append(iface_type)

    role = str(cmdb.get("role") or "").strip()
    if role:
        details.append(f"role {role}")

    ip = monitor.get("ip")
    if not ip or ip == UNROUTABLE_IPV4:
        cmdb_ip = str(cmdb.get("ip") or "").split()
        ip = cmdb_ip[0] if cmdb_ip else None
    if ip and ip != UNROUTABLE_IPV4:
        details.append(str(ip))

    details.append("link up" if monitor.get("link") else "link down")

    return f"{name} ({', '.join(details)})"
