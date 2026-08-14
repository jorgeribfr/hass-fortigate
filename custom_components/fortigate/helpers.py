"""Helpers for FortiGate integration."""

from __future__ import annotations

from typing import Any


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
