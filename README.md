# hass-fortigate

Home Assistant custom integration for Fortinet FortiGate firewalls.

## Features

- Multi-VDOM support (one config entry per VDOM)
- System sensors: CPU, memory, disk, sessions, firmware version
- Selected interface bandwidth (download/upload rates)
- Device tracking via REST API (FortiOS 7/8 compatible)
- Conditional HA cluster and SD-WAN SLA binary sensors

## Installation

Copy `custom_components/fortigate` into your Home Assistant `config/custom_components/` directory and restart HA.

Or install via HACS as a custom repository (see Releases).

## Configuration

Settings → Devices & Services → Add Integration → **FortiGate**

Requires a read-only REST API admin scoped to each VDOM.

## Development

```bash
FGT_HOST=192.168.1.230 FGT_TOKEN='...' FGT_VDOM=root python3 scripts/test_fortigate_api.py
```

## License

Apache-2.0
