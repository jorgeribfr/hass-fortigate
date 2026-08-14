# FortiGate Home Assistant Integration

Monitor Fortinet FortiGate firewalls from Home Assistant: system stats, interface bandwidth, device tracking, and multi-VDOM support via REST API (FortiOS 7/8).

## Features

- One config entry per VDOM
- CPU, memory, disk, session sensors
- Selected interface download/upload rates
- Device trackers (FortiOS 8 `mac` field supported)
- HA cluster and SD-WAN SLA sensors when configured on the firewall

## HACS install

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Add `https://github.com/jorgeribfr/hass-fortigate`, category **Integration**
3. Search **FortiGate** → Install → Restart Home Assistant

## Manual install

Copy `custom_components/fortigate` to `<config>/custom_components/` and restart HA.

## Configuration

**Settings → Devices & Services → Add Integration → FortiGate**

Use a read-only REST API admin scoped to each VDOM. For multiple VDOMs on one firewall, add separate entries (e.g. `root` and `HOME`).

Rotate API tokens periodically and never commit them to git.

## Development

```bash
FGT_HOST=192.168.1.230 FGT_TOKEN='...' FGT_VDOM=root python3 scripts/test_fortigate_api.py
```

Repository: https://github.com/jorgeribfr/hass-fortigate
