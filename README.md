# hass-fortigate

Home Assistant custom integration for Fortinet FortiGate firewalls.

Repository: https://github.com/jorgeribfr/hass-fortigate

## Features

- Multi-VDOM support (one config entry per VDOM)
- System sensors: CPU, memory, disk, sessions, firmware version
- Selected interface bandwidth (download/upload rates)
- Device tracking via REST API (FortiOS 7/8 compatible)
- Conditional HA cluster and SD-WAN SLA binary sensors

## HACS install

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Add `https://github.com/jorgeribfr/hass-fortigate`, category **Integration**
3. Search **FortiGate** → Install → Restart Home Assistant

## Manual install

Copy `custom_components/fortigate` into your Home Assistant `config/custom_components/` directory and restart HA.

## Configuration

**Settings → Devices & Services → Add Integration → FortiGate**

Requires a read-only REST API admin scoped to each VDOM. Add one entry per VDOM (e.g. `root` and `HOME` on the same firewall).

## Security

Use read-only API tokens scoped per VDOM. Rotate tokens if exposed and never commit them to git.

## Development

```bash
FGT_HOST=192.168.1.230 FGT_TOKEN='...' FGT_VDOM=root python3 scripts/test_fortigate_api.py
```

## License

Apache-2.0 — see [LICENSE](LICENSE).
