# FortiGate HA Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a `custom_components/fortigate/` Home Assistant integration with multi-VDOM stats, selected interface bandwidth, device tracking, and conditional HA/SLA sensors over FortiOS 8 REST API.

**Architecture:** Async REST client with Bearer token and per-request `vdom` param; `DataUpdateCoordinator` for stats/interfaces/conditional probes; separate interval loop for dynamic device trackers. One config entry per VDOM with unique ID `{serial}_{vdom}`.

**Tech Stack:** Python 3.11+, Home Assistant 2024.x+, aiohttp, voluptuous (config flow)

## Global Constraints

- Domain name: `fortigate` (not `fortios`)
- FortiOS minimum: 6.4.3; target validation on FortiOS 8.x
- REST only — no SNMP in v1
- Read-only API token; no write/service actions
- One config entry per VDOM; unique_id = `{serial}_{vdom}`
- Interface monitoring: user-selected only (multi-select at setup, min 1)
- Default poll intervals: stats 60s, devices 30s
- Defensive API parsing — never crash on missing keys
- Custom component path: `custom_components/fortigate/` in repo and HA config

---

## File Map

| File | Responsibility |
|---|---|
| `manifest.json` | Integration metadata, aiohttp dependency |
| `const.py` | Domain, config keys, defaults, endpoint paths |
| `api.py` | `FortiGateAPI` async client |
| `coordinator.py` | `FortiGateDataUpdateCoordinator` |
| `config_flow.py` | Multi-step config + options flow |
| `sensor.py` | System + interface rate sensors |
| `binary_sensor.py` | HA peer + SLA health binary sensors |
| `device_tracker.py` | Dynamic MAC-based trackers |
| `__init__.py` | Entry setup, coordinator, platform forwarding |
| `strings.json` / `translations/en.json` | UI strings |

---

### Task 1: Scaffold and constants

**Files:**
- Create: `custom_components/fortigate/manifest.json`
- Create: `custom_components/fortigate/const.py`
- Create: `custom_components/fortigate/strings.json`
- Create: `custom_components/fortigate/translations/en.json`

**Interfaces:**
- Produces: `DOMAIN`, config keys, endpoint constants, defaults

- [ ] **Step 1: Create manifest.json**

```json
{
  "domain": "fortigate",
  "name": "FortiGate",
  "codeowners": ["@jorgerib"],
  "config_flow": true,
  "documentation": "https://github.com/jorgerib/ha",
  "integration_type": "hub",
  "iot_class": "local_polling",
  "requirements": ["aiohttp>=3.9.0"],
  "version": "0.1.0"
}
```

- [ ] **Step 2: Create const.py**

```python
"""Constants for the FortiGate integration."""

DOMAIN = "fortigate"

CONF_VDOM = "vdom"
CONF_INTERFACES = "interfaces"
CONF_STATS_INTERVAL = "stats_interval"
CONF_DEVICE_SCAN_INTERVAL = "device_scan_interval"

DEFAULT_HOST = "192.168.1.1"
DEFAULT_PORT = 443
DEFAULT_VDOM = "root"
DEFAULT_VERIFY_SSL = False
DEFAULT_STATS_INTERVAL = 60
DEFAULT_DEVICE_SCAN_INTERVAL = 30
REST_TIMEOUT = 15
MINIMUM_SUPPORTED_VERSION = "6.4.3"

API_MONITOR_SYSTEM_STATUS = "monitor/system/status"
API_MONITOR_RESOURCE_USAGE = "monitor/system/resource/usage"
API_MONITOR_INTERFACES = "monitor/system/interface"
API_MONITOR_DEVICES = "monitor/user/device/query"
API_MONITOR_HA_PEER = "monitor/system/ha-peer"
API_MONITOR_SDWAN_HEALTH = "monitor/virtual-wan/health-check"

FORTIGATE_DEVICE_MAC = "master_mac"
```

- [ ] **Step 3: Create strings.json and translations/en.json**

`strings.json`:
```json
{
  "config": {
    "step": {
      "user": {
        "title": "FortiGate connection",
        "description": "Connect to a FortiGate VDOM via REST API.",
        "data": {
          "host": "Host",
          "port": "Port",
          "token": "API token",
          "vdom": "VDOM",
          "verify_ssl": "Verify SSL certificate"
        }
      },
      "interfaces": {
        "title": "Select interfaces",
        "description": "Choose interfaces to monitor for bandwidth.",
        "data": {
          "interfaces": "Interfaces"
        }
      },
      "intervals": {
        "title": "Polling intervals",
        "data": {
          "stats_interval": "Stats interval (seconds)",
          "device_scan_interval": "Device scan interval (seconds)"
        }
      }
    },
    "error": {
      "cannot_connect": "Cannot connect to FortiGate.",
      "invalid_auth": "Invalid API token.",
      "unsupported_version": "FortiOS version is too old.",
      "no_interfaces": "Select at least one interface."
    },
    "abort": {
      "already_configured": "This VDOM is already configured."
    }
  }
}
```

Copy identical content to `translations/en.json`.

- [ ] **Step 4: Verify files exist**

Run: `ls custom_components/fortigate/`
Expected: `manifest.json`, `const.py`, `strings.json`, `translations/en.json`

---

### Task 2: Async REST API client

**Files:**
- Create: `custom_components/fortigate/api.py`

**Interfaces:**
- Consumes: constants from `const.py`
- Produces: `FortiGateAPI` with `async_get(path: str, params: dict | None = None) -> dict`

- [ ] **Step 1: Implement api.py**

```python
"""FortiGate REST API client."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .const import REST_TIMEOUT

_LOGGER = logging.getLogger(__name__)


class FortiGateAPIError(Exception):
    """Base FortiGate API error."""


class FortiGateAuthError(FortiGateAPIError):
    """Authentication failed."""


class FortiGateConnectionError(FortiGateAPIError):
    """Connection failed."""


class FortiGateAPI:
    """Async FortiGate monitor API wrapper."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        token: str,
        vdom: str,
        verify_ssl: bool,
    ) -> None:
        self._session = session
        self._host = host
        self._port = port
        self._token = token
        self._vdom = vdom
        self._verify_ssl = verify_ssl

    async def async_get(
        self, path: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        url = f"https://{self._host}:{self._port}/api/v2/{path}"
        headers = {"Authorization": f"Bearer {self._token}"}
        query = {"vdom": self._vdom}
        if params:
            query.update(params)

        try:
            async with self._session.get(
                url,
                headers=headers,
                params=query,
                ssl=self._verify_ssl,
                timeout=aiohttp.ClientTimeout(total=REST_TIMEOUT),
            ) as response:
                if response.status == 401:
                    raise FortiGateAuthError("Unauthorized")
                response.raise_for_status()
                data = await response.json()
                if not isinstance(data, dict):
                    raise FortiGateAPIError("Unexpected non-object JSON response")
                return data
        except FortiGateAuthError:
            raise
        except aiohttp.ClientError as err:
            _LOGGER.debug("FortiGate request failed for %s: %s", path, err)
            raise FortiGateConnectionError(str(err)) from err
```

- [ ] **Step 2: Manual smoke test (after HA install in Task 5)**

In HA Python debug or temporary script, call `monitor/system/status` and confirm JSON with `serial` and `version`.

---

### Task 3: Data coordinator

**Files:**
- Create: `custom_components/fortigate/coordinator.py`

**Interfaces:**
- Consumes: `FortiGateAPI`, `ConfigEntry.data[CONF_INTERFACES]`
- Produces: `FortiGateDataUpdateCoordinator` with `.data` dict:
  - `status`, `resources`, `interfaces`, `ha_peers`, `sdwan_health`, `interface_rates`

- [ ] **Step 1: Implement coordinator.py**

```python
"""Data update coordinator for FortiGate."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FortiGateAPI, FortiGateAPIError
from .const import (
    API_MONITOR_HA_PEER,
    API_MONITOR_INTERFACES,
    API_MONITOR_RESOURCE_USAGE,
    API_MONITOR_SDWAN_HEALTH,
    API_MONITOR_SYSTEM_STATUS,
    CONF_INTERFACES,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class FortiGateCoordinatorData:
    status: dict[str, Any] = field(default_factory=dict)
    resources: dict[str, Any] = field(default_factory=dict)
    interfaces: dict[str, dict[str, Any]] = field(default_factory=dict)
    interface_rates: dict[str, dict[str, float]] = field(default_factory=dict)
    ha_peers: list[dict[str, Any]] = field(default_factory=list)
    sdwan_health: list[dict[str, Any]] = field(default_factory=list)


class FortiGateDataUpdateCoordinator(DataUpdateCoordinator[FortiGateCoordinatorData]):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: FortiGateAPI,
    ) -> None:
        self.api = api
        self.entry = entry
        self._selected_interfaces = set(entry.data[CONF_INTERFACES])
        self._prev_iface_bytes: dict[str, tuple[int, int]] = {}
        update_interval = timedelta(seconds=entry.data.get("stats_interval", 60))
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=update_interval,
        )

    async def _async_update_data(self) -> FortiGateCoordinatorData:
        data = FortiGateCoordinatorData()
        try:
            status = await self.api.async_get(API_MONITOR_SYSTEM_STATUS)
            data.status = status if isinstance(status, dict) else {}

            resources = await self.api.async_get(API_MONITOR_RESOURCE_USAGE)
            data.resources = resources.get("results", resources)

            iface_resp = await self.api.async_get(
                API_MONITOR_INTERFACES,
                params={"include_vlan": "true"},
            )
            results = iface_resp.get("results", {})
            if isinstance(results, list):
                iface_map = {i.get("name", ""): i for i in results if i.get("name")}
            elif isinstance(results, dict):
                iface_map = results
            else:
                iface_map = {}

            for name in self._selected_interfaces:
                if name in iface_map:
                    data.interfaces[name] = iface_map[name]

            data.interface_rates = self._compute_rates(data.interfaces)
            data.ha_peers = await self._fetch_optional_list(API_MONITOR_HA_PEER)
            data.sdwan_health = await self._fetch_optional_list(API_MONITOR_SDWAN_HEALTH)
        except FortiGateAPIError as err:
            raise UpdateFailed(str(err)) from err

        return data

    async def _fetch_optional_list(self, path: str) -> list[dict[str, Any]]:
        try:
            resp = await self.api.async_get(path)
        except FortiGateAPIError:
            return []
        results = resp.get("results", [])
        return results if isinstance(results, list) else []

    def _compute_rates(
        self, interfaces: dict[str, dict[str, Any]]
    ) -> dict[str, dict[str, float]]:
        rates: dict[str, dict[str, float]] = {}
        interval = self.update_interval.total_seconds() or 60.0
        for name, iface in interfaces.items():
            rx = int(iface.get("rx_bytes", 0))
            tx = int(iface.get("tx_bytes", 0))
            prev = self._prev_iface_bytes.get(name)
            if prev is not None:
                rates[name] = {
                    "download": max(0.0, (rx - prev[0]) / interval),
                    "upload": max(0.0, (tx - prev[1]) / interval),
                }
            self._prev_iface_bytes[name] = (rx, tx)
        return rates
```

---

### Task 4: Config flow

**Files:**
- Create: `custom_components/fortigate/config_flow.py`

**Interfaces:**
- Produces: config entry `data` keys: `host`, `port`, `token`, `vdom`, `verify_ssl`, `interfaces`, `stats_interval`, `device_scan_interval`
- Produces: `unique_id = f"{serial}_{vdom}"`

- [ ] **Step 1: Implement config_flow.py**

Use `ConfigFlow` with steps: `user` → `interfaces` → `intervals` → create entry.

Key logic:
- On `user` submit, store `_data` and proceed to `interfaces` (do not create entry yet)
- Before `interfaces`, call `monitor/system/status` to validate and get `serial`
- Call `monitor/system/interface` to build `vol.Schema({vol.Required(CONF_INTERFACES): cv.multi_select({name: name for name in names})})`
- Set `await self.async_set_unique_id(f"{serial}_{vdom}")` then `self._abort_if_unique_id_configured()`
- On `intervals`, call `async_create_entry(title=f"{host} ({vdom})", data={...})`

Handle errors: `FortiGateAuthError` → `invalid_auth`, `FortiGateConnectionError` → `cannot_connect`, version check → `unsupported_version`.

Add `OptionsFlow` to re-select interfaces and intervals; update `entry.data` via `self.hass.config_entries.async_update_entry`.

---

### Task 5: Entry setup and sensor platform (Phase 1)

**Files:**
- Create: `custom_components/fortigate/__init__.py`
- Create: `custom_components/fortigate/sensor.py`

**Interfaces:**
- `async_setup_entry` creates shared `aiohttp.ClientSession`, `FortiGateAPI`, coordinator, forwards `sensor` platform
- Sensors read from `coordinator.data`

- [ ] **Step 1: Implement __init__.py**

```python
"""FortiGate integration."""

from __future__ import annotations

import logging

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN, CONF_VERIFY_SSL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FortiGateAPI
from .const import CONF_VDOM, DOMAIN
from .coordinator import FortiGateDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    api = FortiGateAPI(
        session,
        entry.data[CONF_HOST],
        entry.data[CONF_PORT],
        entry.data[CONF_TOKEN],
        entry.data[CONF_VDOM],
        entry.data[CONF_VERIFY_SSL],
    )
    coordinator = FortiGateDataUpdateCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {"api": api, "coordinator": coordinator}

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok
```

- [ ] **Step 2: Implement sensor.py with system sensors**

Create `FortiGateSensor(CoordinatorEntity, SensorEntity)` base.

System sensors (always):
- `cpu_usage` — from `resources["cpu"][0]["current"]` (defensive get)
- `memory_usage` — `resources["mem"][0]["current"]`
- `disk_usage` — `resources["disk"][0]["current"]`
- `sessions_ipv4` — `resources["session"][0]["current"]`
- `sessions_ipv6` — `resources["session6"][0]["current"]`
- `session_setup_rate` — `resources["setuprate"][0]["current"]`
- `uptime` — `SensorDeviceClass.TIMESTAMP` from `status["results"]["uptime"]` or computed

Use `_attr_entity_registry_enabled_default = True` and device_info linking to FortiGate hub device.

- [ ] **Step 3: Deploy and verify Phase 1**

Copy `custom_components/fortigate/` to HA config directory.
Restart HA → Settings → Devices & Services → Add Integration → FortiGate.
Add first VDOM entry; confirm system sensors populate within 60s.

---

### Task 6: Interface bandwidth sensors (Phase 2)

**Files:**
- Modify: `custom_components/fortigate/sensor.py`

**Interfaces:**
- Consumes: `coordinator.data.interface_rates[name]["download"|"upload"]`

- [ ] **Step 1: Add per-interface sensors**

For each name in `entry.data[CONF_INTERFACES]`, create:
- `sensor.fortigate_{vdom}_{iface}_download` — unit `DataRate.BYTES_PER_SECOND`
- `sensor.fortigate_{vdom}_{iface}_upload` — unit `DataRate.BYTES_PER_SECOND`

Skip rate values on first poll (no delta yet) — state `unknown` until second poll.

- [ ] **Step 2: Verify under traffic**

Generate traffic on a selected interface; confirm download/upload sensors show non-zero values after second poll cycle.

---

### Task 7: Device tracking (Phase 3)

**Files:**
- Create: `custom_components/fortigate/device_tracker.py`
- Modify: `custom_components/fortigate/__init__.py` — add `Platform.DEVICE_TRACKER`, device poll loop
- Create: `custom_components/fortigate/firewall_devices.py` (optional helper for device state)

**Interfaces:**
- Produces: dynamic `device_tracker` entities keyed by MAC
- Uses dispatcher signals `fortigate-{entry_id}-device-new` and `fortigate-{entry_id}-device-update`

- [ ] **Step 1: Add device poll loop in __init__.py**

Separate `async_track_time_interval` calling `async_update_devices()` every `device_scan_interval`.

- [ ] **Step 2: Implement device_tracker.py**

Adapt from [hass_fortios/device_tracker.py](https://github.com/kimfrellsen/hass_fortios/blob/master/fortios/device_tracker.py):

```python
for device in results.get("results", []):
    mac = device.get(FORTIGATE_DEVICE_MAC)
    if not mac:
        _LOGGER.debug("Skipping device without master_mac: %s", device)
        continue
    mac = mac.upper()
    ...
```

Expose `is_connected` from `device.get("is_online", False)`.
Attributes: hostname, ipv4_address, os_name, os_version, hardware_vendor, hardware_family, last_seen.

- [ ] **Step 3: Verify**

Confirm new phone/laptop on VDOM network appears as device_tracker within scan interval.

---

### Task 8: HA cluster and SLA binary sensors (Phase 4)

**Files:**
- Create: `custom_components/fortigate/binary_sensor.py`
- Modify: `custom_components/fortigate/__init__.py` — add `Platform.BINARY_SENSOR`

**Interfaces:**
- Consumes: `coordinator.data.ha_peers`, `coordinator.data.sdwan_health`

- [ ] **Step 1: Implement binary_sensor.py**

HA sensors — only if `ha_peers` non-empty:
- `binary_sensor.fortigate_{vdom}_ha_peer_{serial}` — on if peer healthy/synced (map fields from API response)

SLA sensors — only if `sdwan_health` non-empty:
- One binary sensor per health check name — on if status indicates pass/healthy

If lists empty, register no binary sensors for that category.

- [ ] **Step 2: Validate endpoint shapes on FortiOS 8**

If `monitor/system/ha-peer` or `monitor/virtual-wan/health-check` return unexpected JSON, adjust field mapping in binary_sensor.py and document in spec errata.

---

### Task 9: Options flow and multi-VDOM verification

**Files:**
- Modify: `custom_components/fortigate/config_flow.py`

- [ ] **Step 1: Complete OptionsFlowHandler**

Allow changing `interfaces`, `stats_interval`, `device_scan_interval`.
On interface change, call `coordinator.async_update_listeners()` and reload sensor platform or request coordinator refresh.

- [ ] **Step 2: Add second VDOM entry**

Add another config entry with same host but different VDOM name and token.
Confirm unique entities per VDOM and no collision.

- [ ] **Step 3: Remove legacy fortios YAML if present**

Check `configuration.yaml` for `device_tracker: - platform: fortios` and remove to avoid duplicate trackers.

---

## Manual Test Checklist

- [ ] Config flow succeeds for VDOM `root`
- [ ] Config flow succeeds for a second VDOM on same host
- [ ] Duplicate VDOM entry aborts with `already_configured`
- [ ] Invalid token shows `invalid_auth`
- [ ] CPU/memory/disk/sessions sensors update
- [ ] Interface download/upload rates non-zero under traffic (after 2nd poll)
- [ ] Device trackers created for online clients
- [ ] Missing `master_mac` devices skipped without crash
- [ ] HA binary sensors appear only on HA-paired firewall
- [ ] SLA binary sensors appear only when SD-WAN health checks configured
- [ ] Options flow changes interfaces without re-adding integration
- [ ] Integration recovers after brief FortiGate unreachable period

## Spec Coverage Check

| Spec requirement | Task |
|---|---|
| Custom component `fortigate` domain | Task 1 |
| Multi-VDOM one entry each | Task 4, 9 |
| FortiOS 8 REST | Task 2, 5 |
| System stats + uptime | Task 5 |
| Selected interface bandwidth | Task 6 |
| Device tracking | Task 7 |
| HA cluster conditional | Task 8 |
| SLA conditional | Task 8 |
| Config + options flow | Task 4, 9 |
| Defensive parsing | Task 2, 7 |

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-08-14-fortigate-ha-integration.md`.

**Two execution options:**

1. **Subagent-Driven (recommended)** — fresh subagent per task, review between tasks
2. **Inline Execution** — implement tasks in this session with checkpoints

Which approach?
