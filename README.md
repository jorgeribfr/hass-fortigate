# FortiGate for Home Assistant

[![Validate](https://github.com/jorgeribfr/hass-fortigate/actions/workflows/validate.yaml/badge.svg)](https://github.com/jorgeribfr/hass-fortigate/actions/workflows/validate.yaml)

A custom Home Assistant integration for **Fortinet FortiGate** firewalls.
Monitors system health, interface bandwidth, HA cluster peers, SD-WAN SLAs,
and tracks connected clients — all through the FortiOS REST API.

---

## Features

| Category | Details |
|----------|---------|
| **System sensors** | CPU, memory, disk usage, IPv4/IPv6 session counts, session setup rate, firmware version |
| **Interface bandwidth** | Per-interface download/upload rate (bytes/s) for selected interfaces, VLANs, and aggregates |
| **Device tracking** | Client inventory via `monitor/user/device/query` with reverse DNS enrichment |
| **Device activity** | Per-client bandwidth, sessions, and top apps from FortiView realtime statistics |
| **HA cluster** | Binary connectivity sensor per HA peer |
| **SD-WAN** | Binary health-check sensor per SLA (supports FortiOS 7 and 8 payload shapes) |
| **Multi-VDOM** | One config entry per VDOM — same firewall can expose multiple VDOMs side-by-side |
| **Credential management** | Application Credentials store, re-auth flow, reconfigure flow |
| **Clear tracked devices** | Button entity to bulk-remove all tracked clients from HA |

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        Home Assistant                            │
│                                                                  │
│  ┌────────────────┐   ┌──────────────────────────────────────┐   │
│  │ Application    │   │ Config Entry (per VDOM)              │   │
│  │ Credentials    │   │                                      │   │
│  │ Store          │   │  host / port / token / ssl / vdom    │   │
│  └───────┬────────┘   └──────────┬───────────────────────────┘   │
│          │                       │                               │
│          │  ┌────────────────────▼───────────────────────┐       │
│          │  │          FortiGateAPI (api.py)              │       │
│          │  │  Bearer-token REST client (aiohttp)        │       │
│          │  └────────────────────┬───────────────────────┘       │
│          │                       │                               │
│    ┌─────▼───────┐   ┌──────────▼──────────┐  ┌──────────────┐  │
│    │ Config Flow  │   │  Coordinator        │  │ Device       │  │
│    │ (setup /     │   │  (periodic poll)    │  │ Manager      │  │
│    │  reauth /    │   │                     │  │ (client scan │  │
│    │  reconfigure)│   │  status / resources │  │  + rDNS)     │  │
│    └─────────────┘   │  interfaces / rates  │  └──────┬───────┘  │
│                       │  HA peers / SD-WAN  │         │          │
│                       └──────────┬──────────┘         │          │
│                                  │                    │          │
│         ┌────────────────────────┼────────────────────┘          │
│         │                        │                               │
│    ┌────▼────┐  ┌────────▼───────┐  ┌──────────────┐  ┌───────┐ │
│    │ Device  │  │ Sensor /       │  │ Binary       │  │Button │ │
│    │ Tracker │  │ System + Iface │  │ Sensor       │  │ Clear │ │
│    └─────────┘  └────────────────┘  │ HA / SD-WAN  │  └───────┘ │
│                                     └──────────────┘            │
└──────────────────────────────────────────────────────────────────┘
         │
         │  HTTPS + Bearer Token
         ▼
┌──────────────────────┐
│  FortiGate Firewall  │
│  FortiOS ≥ 6.4.3     │
│  REST API v2          │
└──────────────────────┘
```

### API Endpoints Used

| Endpoint | Purpose |
|----------|---------|
| `monitor/system/status` | Serial, model, firmware, version check |
| `monitor/system/resource/usage` | CPU, memory, disk, session counters |
| `monitor/system/interface` | Interface stats (rx/tx bytes, link state) |
| `monitor/user/device/query` | Connected client inventory |
| `monitor/fortiview/realtime-statistics` | Per-client sessions, bytes, and bandwidth |
| `monitor/system/ha-peer` | HA cluster peer status |
| `monitor/virtual-wan/health-check` | SD-WAN SLA health checks |
| `cmdb/system/vdom` | VDOM enumeration |
| `cmdb/system/interface` | Interface metadata (alias, type, role, IP) |

---

## Prerequisites

- **FortiOS ≥ 6.4.3** (tested up to 8.x)
- **Home Assistant ≥ 2025.3**
- A **read-only REST API administrator** on the FortiGate

### Creating the API Token

1. On your FortiGate, go to **System → Administrators**
2. Click **Create New → REST API Admin**
3. Set a name (e.g. `hass-readonly`), assign a **read-only** admin profile
4. Scope it to the VDOM(s) you want to monitor
5. Optionally restrict **Trusted Hosts** to your HA instance's IP
6. Copy the generated token — it is shown only once

---

## Installation

### HACS (recommended)

1. Open **HACS → Integrations → ⋮ → Custom repositories**
2. Add `https://github.com/jorgeribfr/hass-fortigate` as category **Integration**
3. Search **FortiGate** → **Install**
4. Restart Home Assistant

### Manual

Copy the `custom_components/fortigate` folder into your HA `config/custom_components/` directory and restart.

---

## Configuration

**Settings → Devices & Services → Add Integration → FortiGate**

The config flow walks through four steps:

```
Step 1: Connection          Step 2: VDOM         Step 3: Interfaces      Step 4: Intervals
┌────────────────────┐   ┌──────────────┐   ┌──────────────────────┐  ┌────────────────────┐
│ Host:    ________  │   │ VDOM: [root] │   │ ☑ port1 (LAN, phy)  │  │ ☑ Device tracking  │
│ Port:    [443]     │──▶│              │──▶│ ☐ wan1  (WAN, phy)  │─▶│ Stats:   [60] sec  │
│ Token:   ________  │   │              │   │ ☑ agg0.100 (vlan)   │  │ Devices: [30] sec  │
│ SSL:     [✓]       │   └──────────────┘   └──────────────────────┘  └────────────────────┘
└────────────────────┘
```

Add one entry per VDOM (e.g. `root` and `HOME` on the same firewall).

### Options Flow

After setup, change monitored interfaces, polling intervals, or toggle device tracking from the integration card → **Configure**.

### Re-authentication

If the API token expires or is revoked, the integration automatically enters a **re-auth** state. Click **Reconfigure** on the integration card to enter a new token without removing the entry.

### Reconfigure

Change host, port, token, or SSL settings at any time from the integration card → **Reconfigure**.

### Application Credentials

API tokens are stored in the HA Application Credentials store (**Settings → Devices & Services → Application Credentials**). The fields are labelled **Profile name** (identifier) and **API token** (the secret).

---

## Entities

### Sensors (per VDOM)

| Entity ID suffix | Description | Unit | Class |
|------------------|-------------|------|-------|
| `cpu_usage` | Firewall CPU utilisation | % | measurement |
| `memory_usage` | RAM utilisation | % | measurement |
| `disk_usage` | Disk utilisation | % | measurement |
| `sessions_ipv4` | Active IPv4 sessions | — | measurement |
| `sessions_ipv6` | Active IPv6 sessions | — | measurement |
| `session_setup_rate` | New sessions per second | — | measurement |
| `firmware_version` | FortiOS version + build | — | diagnostic |

### Interface Rate Sensors (per selected interface)

| Entity ID suffix | Description | Unit |
|------------------|-------------|------|
| `interface_{name}_download` | Receive rate | B/s |
| `interface_{name}_upload` | Transmit rate | B/s |

### Device Activity Sensors (per client MAC)

Each tracked or FortiView-visible client gets an **Activity** sensor on the same device as its tracker:
- State: current FortiView bandwidth (`tx_bandwidth` + `rx_bandwidth`, B/s)
- Attributes: sessions, bytes sent/received, upload/download rates, IP, interface, top applications
- `0` when the client is known but currently absent from FortiView

### Binary Sensors

| Type | Entity ID pattern | Device class |
|------|-------------------|--------------|
| HA peer | `ha_peer_{serial}` | connectivity |
| SD-WAN SLA | `sla_{check_name}` | connectivity |

### Device Tracker

Each connected client appears as a `device_tracker` entity with:
- MAC-based unique ID (compatible with other router integrations)
- Hostname (FortiGate-reported or reverse DNS)
- IP address, vendor, OS, hardware type as extra attributes
- Automatic icon based on device family (laptop, phone, router, etc.)

### Button

| Entity | Description |
|--------|-------------|
| **Clear tracked devices** | Removes all FortiGate-tracked client entities and devices from HA. Online clients reappear on the next scan. |

---

## Project Structure

```
hass-fortigate/
├── custom_components/fortigate/
│   ├── __init__.py                 # Entry setup / unload / device registry
│   ├── api.py                      # Async FortiGate REST client
│   ├── application_credentials.py  # HA Application Credentials platform
│   ├── binary_sensor.py            # HA peer + SD-WAN health sensors
│   ├── button.py                   # Clear tracked devices button
│   ├── config_flow.py              # Setup / reauth / reconfigure / options flows
│   ├── const.py                    # Domain constants, API paths, defaults
│   ├── coordinator.py              # DataUpdateCoordinator (periodic polling)
│   ├── device_manager.py           # Client inventory + reverse DNS
│   ├── device_tracker.py           # ScannerEntity per connected client
│   ├── dns.py                      # Reverse DNS helpers
│   ├── helpers.py                  # Utility functions (SD-WAN, slugify, labels)
│   ├── brand/                      # Integration icon/logo (HA 2026.3+ brands API)
│   ├── manifest.json               # Integration metadata
│   ├── sensor.py                   # System, interface, and per-client activity sensors
│   ├── strings.json                # UI strings (source of truth)
│   └── translations/en.json        # English translations
├── tests/
│   ├── common.py                   # Shared fixtures and mock data
│   ├── conftest.py                 # Pytest configuration and fixtures
│   ├── test_api.py
│   ├── test_binary_sensor.py
│   ├── test_button.py
│   ├── test_config_flow.py         # Includes reauth + reconfigure tests
│   ├── test_const.py
│   ├── test_coordinator.py         # Includes ConfigEntryAuthFailed test
│   ├── test_device_manager.py
│   ├── test_device_tracker.py
│   ├── test_dns.py
│   ├── test_helpers.py
│   ├── test_init.py
│   └── test_sensor.py
├── brands/fortigate/               # Source copies for custom_components/fortigate/brand/
├── .github/workflows/validate.yaml # CI: syntax, tests (100% coverage), hassfest
├── requirements_test.txt
└── pytest.ini                      # 100% branch coverage enforced
```

---

## Development

```bash
# Clone and set up
git clone https://github.com/jorgeribfr/hass-fortigate.git
cd hass-fortigate
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements_test.txt

# Run tests (100% coverage required)
pytest --cov=custom_components/fortigate --cov-report=term-missing --cov-fail-under=100
```

### CI Pipeline

Every push/PR to `main` runs:
1. **Python syntax check** (`compileall`)
2. **Full test suite** with 100% branch coverage gate
3. **Hassfest validation** (manifest, strings, translations)

---

## Security

- Use **read-only** API tokens scoped to each VDOM
- Restrict **Trusted Hosts** on the FortiGate API admin to your HA IP
- Rotate tokens if exposed — never commit them to git
- The integration stores tokens in the HA config entry (encrypted at rest) and in the Application Credentials store
- All API communication is HTTPS with optional SSL certificate verification

---

## License

Apache-2.0 — see [LICENSE](LICENSE).
