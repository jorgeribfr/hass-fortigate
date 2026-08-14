# FortiGate Home Assistant Custom Integration

Custom component providing FortiGate monitoring for Home Assistant:

- System stats (CPU, memory, disk, sessions)
- Selected interface bandwidth
- Device tracking per VDOM
- Conditional HA peer and SD-WAN SLA sensors

## Install

1. Copy `custom_components/fortigate/` into your Home Assistant config directory.
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration → FortiGate**.
4. Add **one config entry per VDOM** (e.g. `root`, then `HOME`).

## FortiGate setup

- Create a read-only REST API admin
- Scope the API user to each VDOM you monitor
- Allow HTTPS on the interface Home Assistant can reach

## FortiOS 8 notes

- Device inventory uses the `mac` field (not legacy `master_mac`)
- Your firewall exposes VDOMs via `cmdb/system/vdom` (`root`, `HOME`, etc.)
- HA cluster and SD-WAN SLA sensors appear only when configured on the VDOM

## Local API smoke test

```bash
FGT_HOST=192.168.1.230 FGT_TOKEN='your-token' FGT_VDOM=root python3 scripts/test_fortigate_api.py
```

Do not commit API tokens to git.

## Remove legacy integration

If you use the built-in YAML `fortios` device tracker, remove it from `configuration.yaml` to avoid duplicate entities.
