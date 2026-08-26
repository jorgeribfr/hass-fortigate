"""Shared fixtures and mock data for FortiGate tests."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN, CONF_VERIFY_SSL

from custom_components.fortigate.const import (
    CONF_DEVICE_SCAN_INTERVAL,
    CONF_INTERFACES,
    CONF_STATS_INTERVAL,
    CONF_VDOM,
)

ENTRY_ID = "test_entry_id"
UNIQUE_ID = "FG100FTK20024742_HOME"

ENTRY_DATA = {
    CONF_HOST: "192.168.1.230",
    CONF_PORT: 443,
    CONF_TOKEN: "test-token",
    CONF_VERIFY_SSL: False,
    CONF_VDOM: "HOME",
    CONF_INTERFACES: ["port1", "agg0.100"],
    CONF_STATS_INTERVAL: 60,
    CONF_DEVICE_SCAN_INTERVAL: 30,
}

STATUS_RESPONSE = {
    "serial": "FG100FTK20024742",
    "version": "8.0.0",
    "build": 167,
    "results": {"model": "FG100F"},
}

RESOURCE_RESPONSE = {
    "results": {
        "cpu": [{"current": 5.0}],
        "mem": [{"current": 58.0}],
        "disk": [{"current": 0.0}],
        "session": [{"current": 12098.0}],
        "session6": [{"current": 10264.0}],
        "setuprate": [{"current": 23.0}],
    }
}

INTERFACE_RESPONSE = {
    "results": {
        "port1": {
            "name": "port1",
            "link": True,
            "ip": "192.168.1.1",
            "rx_bytes": 1000,
            "tx_bytes": 500,
            "alias": "LAN",
        },
        "agg0.100": {
            "name": "agg0.100",
            "link": True,
            "ip": "10.0.0.1",
            "rx_bytes": 2000,
            "tx_bytes": 800,
        },
        "down0": {
            "name": "down0",
            "link": False,
        },
        "agg0": {
            "name": "agg0",
            "link": True,
            "rx_bytes": 4000,
            "tx_bytes": 1600,
        },
    }
}

VDOM_RESPONSE = {
    "results": [
        {"name": "root", "short-name": "root"},
        {"name": "HOME", "short-name": "home-vdom"},
    ]
}

DEVICE_RESPONSE = {
    "results": [
        {
            "mac": "00:11:22:33:44:55",
            "hostname": "laptop-1",
            "ipv4_address": "192.168.1.50",
            "is_online": True,
            "hardware_family": "laptop",
            "hardware_vendor": "Dell",
            "hardware_type": "Computer",
            "vdom": "HOME",
        },
        {
            "mac": "AA:BB:CC:DD:EE:FF",
            "ipv4_address": "192.168.1.51",
            "is_online": False,
            "hardware_vendor": "Apple",
            "os_name": "iOS",
            "device_type": "Phone",
        },
        {
            "master_mac": "DE:AD:BE:EF:00:01",
            "ipv4_address": "192.168.1.52",
            "hardware_type": "unknown",
            "device_type": "unknown",
        },
        {"ipv4_address": "192.168.1.53"},
        "not-a-dict",
    ]
}

HA_PEER_RESPONSE = {
    "results": [
        {"serial": "FG100SECOND", "status": "synced"},
        {"serial_no": "FG100THIRD", "sync_status": "down"},
    ]
}

SDWAN_LIST_RESPONSE = {
    "results": [
        {"name": "Cloudflare", "status": "up"},
        {"name": "Cloudflare IPV6", "status": True},
    ]
}

SDWAN_DICT_RESPONSE = {
    "results": {
        "wan1": {"status": 1, "state": "pass"},
        "wan2": {"status": "dead"},
    }
}

SDWAN_FORTIOS8_RESPONSE = {
    "results": [
        {
            "name": "Cloudflare",
            "members": [
                {
                    "interface": "wan1",
                    "state": "alive",
                    "latency": 0.05,
                    "jitter": 0.01,
                    "packet_loss": 0.0,
                }
            ],
        },
        {
            "name": "Cloudflare IPV6",
            "members": [
                {
                    "interface": "wan1",
                    "state": "dead",
                    "packet_loss": 100.0,
                }
            ],
        },
    ]
}

SDWAN_DICT_MEMBERS_RESPONSE = {
    "results": {
        "Cloudflare": [
            {"interface": "wan1", "state": "alive"},
            {"interface": "wan2", "state": "dead"},
        ],
        "Cloudflare IPV6": [
            {"interface": "wan1", "state": "alive"},
        ],
    }
}

# FortiOS 8.0 monitor/virtual-wan/health-check on this firewall:
# results[check_name][interface_name] = {status: "up"|"down", latency, ...}
# There is no members[] list and no state field.
SDWAN_FORTIOS8_INTERFACE_MAP_RESPONSE = {
    "results": {
        "Cloudflare": {
            "agg0.100": {
                "status": "up",
                "latency": 2.825,
                "jitter": 0.31,
                "packet_loss": 0.0,
                "packet_sent": 853591,
                "packet_received": 853193,
                "sla_targets_met": [],
                "session": 13904,
                "tx_bandwidth": 1182923,
                "rx_bandwidth": 1475852,
                "state_changed": 1786273570,
            },
            "agg0.200": {
                "status": "up",
                "latency": 32.258,
                "jitter": 13.457,
                "packet_loss": 1.0,
                "packet_sent": 853591,
                "packet_received": 851940,
                "sla_targets_met": [],
                "session": 8,
                "tx_bandwidth": 18263,
                "rx_bandwidth": 42389,
                "state_changed": 1786676170,
            },
        },
        "Cloudflare IPV6": {
            "agg0.100": {
                "status": "up",
                "latency": 2.996,
                "jitter": 0.238,
                "packet_loss": 0.0,
            },
            "agg0.200": {
                "status": "down",
                "latency": 0.0,
                "jitter": 0.0,
                "packet_loss": 100.0,
            },
        },
    }
}
