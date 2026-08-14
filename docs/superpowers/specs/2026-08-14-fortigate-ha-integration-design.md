# FortiGate Home Assistant Custom Integration — Design Spec

**Date:** 2026-08-14  
**Status:** Approved  
**Scope:** Custom component for personal Home Assistant instance

## Summary

Build a new Home Assistant custom integration (`fortigate` domain) that monitors FortiGate firewalls running FortiOS 8 via REST API. Each config entry represents one VDOM on one firewall. The integration provides system stats, selected interface bandwidth, device tracking, HA cluster status (when applicable), and Performance SLA health (when configured).

## Requirements

### Deployment
- Custom component installed under `custom_components/fortigate/` in the HA config directory
- Source maintained in this repository at `custom_components/fortigate/`
- Does not replace or depend on the legacy built-in `fortios` YAML integration

### Multi-VDOM
- One Home Assistant config entry per VDOM
- Same physical FortiGate may have multiple entries (e.g. `root`, `tenant_a`)
- Unique ID: `{serial}_{vdom}`
- Every API request includes `vdom` query parameter

### FortiOS Version
- Target: FortiOS 8.x (user environment)
- Minimum supported: 6.4.3 (validated at config flow)

### Stats (full set)
| Category | Metrics |
|---|---|
| System | CPU %, memory %, disk %, IPv4/IPv6 sessions, session setup rate, uptime |
| Interfaces | Download/upload rate (bytes/s) for user-selected interfaces only |
| HA cluster | Mode and peer status — created only when HA is detected |
| Performance SLA | Per health-check pass/fail or latency — created only when SD-WAN health checks exist |

### Device Tracking
- Track all MAC-addressed devices visible in the VDOM via `monitor/user/device/query`
- Expose as `device_tracker` entities with hostname, IP, OS, hardware family, last_seen, is_online attributes
- Defensive parsing when API fields (e.g. `master_mac`) are absent

### Configuration
- UI config flow (no YAML required)
- Multi-step setup: connection → validate → interface selection → intervals
- Options flow to change interfaces and poll intervals without re-adding
- Read-only REST API token scoped per VDOM

### Polling Defaults
- System/stats coordinator: 60 seconds
- Device tracking: 30 seconds (configurable)

## Architecture

```
Config Flow → Config Entry (host, port, token, vdom, interfaces, intervals)
                    ↓
            FortiGateAPI (async REST, Bearer token)
                    ↓
         DataUpdateCoordinator (stats + interfaces + conditional HA/SLA)
                    ↓
    ┌───────────────┼───────────────┐
    Sensor    Binary Sensor    Device Tracker
```

Device tracking uses a separate poll loop (existing pattern from `hass_fortios`) because device lists change dynamically and use a different endpoint cadence.

## REST API Endpoints

| Purpose | Endpoint | Notes |
|---|---|---|
| Validate / uptime / serial | `GET monitor/system/status` | Config flow + uptime sensor |
| Resource usage | `GET monitor/system/resource/usage` | CPU, mem, disk, sessions |
| Interface list + counters | `GET monitor/system/interface` | Multi-select at setup; filter to selected |
| Device inventory | `GET monitor/user/device/query` | Device trackers |
| HA peers | `GET monitor/system/ha-peer` | Conditional; validate on FortiOS 8 |
| SD-WAN health | `GET monitor/virtual-wan/health-check` | Conditional; validate on FortiOS 8 |

All requests: `https://{host}:{port}/api/v2/{path}?vdom={vdom}` with `Authorization: Bearer {token}`.

Interface bandwidth is computed client-side as delta of `rx_bytes`/`tx_bytes` between coordinator updates, converted to bytes/s.

## Entity Naming

Prefix: `fortigate_{vdom_slug}_` (slug = lowercase, non-alphanumeric → `_`)

Examples:
- `sensor.fortigate_root_cpu_usage`
- `sensor.fortigate_tenant_a_interface_wan1_download`
- `binary_sensor.fortigate_root_sla_primary_wan`
- `device_tracker.fortigate_root_iphone_john`

## File Structure

```
custom_components/fortigate/
├── __init__.py
├── manifest.json
├── config_flow.py
├── const.py
├── api.py
├── coordinator.py
├── sensor.py
├── binary_sensor.py
├── device_tracker.py
├── strings.json
└── translations/en.json
```

## Config Flow Steps

1. **user** — host, port (443), token, vdom, verify_ssl (default false)
2. **link** — validate credentials and FortiOS version; set unique_id = `{serial}_{vdom}`
3. **interfaces** — fetch interface list; multi-select (required, min 1)
4. **intervals** — stats_interval (60s), device_scan_interval (30s)
5. **create_entry**

Options flow: re-select interfaces, change intervals.

## Implementation Phases

| Phase | Deliverable |
|---|---|
| 1 | API client, config flow, coordinator, system sensors, uptime |
| 2 | Selected interface bandwidth sensors |
| 3 | Device tracking (adapted from hass_fortios, hardened for v8) |
| 4 | Conditional HA cluster + SLA binary sensors |

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| FortiOS 8 API response shape changes | Defensive `.get()` parsing; log and skip malformed records |
| `master_mac` missing on devices | Skip device, log warning; do not crash coordinator |
| Slow device offline detection | Document FortiGate `device-idle-timeout`; no HA-side workaround in v1 |
| HA/SLA endpoints differ on v8 | Probe at setup; create entities only when data returned |
| Entity explosion | User selects interfaces at setup (requirement B) |
| Legacy `fortios` YAML conflict | Document: remove YAML `device_tracker: platform: fortios` if present |

## Out of Scope (v1)

- SNMP monitoring
- HACS publication
- Home Assistant core upstream contribution
- Firewall policy control or write operations
- Automatic VDOM discovery (user enters VDOM name manually)

## FortiGate Prerequisites

- REST API admin with read-only access
- API user scoped to each monitored VDOM
- HTTPS allowed on the management interface HA reaches
- Performance SLA / SD-WAN health checks configured on VDOM (for SLA entities)

## Success Criteria

- [ ] Can add two config entries for two VDOMs on the same FortiGate
- [ ] System sensors update every 60s with plausible values
- [ ] Selected interface sensors show non-zero rates under traffic
- [ ] Device trackers appear for connected clients in each VDOM
- [ ] HA/SLA entities appear only when applicable
- [ ] Integration survives API hiccups without crashing HA
- [ ] Options flow allows changing monitored interfaces without re-entry
