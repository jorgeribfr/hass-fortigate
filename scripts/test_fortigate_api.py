#!/usr/bin/env python3
"""Smoke-test FortiGate REST endpoints and discover per-device activity metrics."""

from __future__ import annotations

import asyncio
import os
from collections import Counter, defaultdict
from typing import Any

import aiohttp


async def fgt_get(
    session: aiohttp.ClientSession,
    host: str,
    token: str,
    path: str,
    vdom: str = "HOME",
    params: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    url = f"https://{host}/api/v2/{path}"
    headers = {"Authorization": f"Bearer {token}"}
    query: dict[str, Any] = {"vdom": vdom}
    if params:
        query.update(params)
    async with session.get(url, headers=headers, params=query, ssl=False) as resp:
        try:
            payload = await resp.json()
        except aiohttp.ContentTypeError:
            payload = {"error": await resp.text()}
        if not isinstance(payload, dict):
            payload = {"error": "non-object JSON", "results": payload}
        return resp.status, payload


def resource_current(resources: dict, key: str):
    entry = resources.get(key)
    if isinstance(entry, list) and entry:
        return entry[0].get("current")
    return None


def _results_list(payload: dict[str, Any]) -> list[dict[str, Any]]:
    results = payload.get("results")
    if isinstance(results, list):
        return [item for item in results if isinstance(item, dict)]
    if isinstance(results, dict):
        details = results.get("details")
        if isinstance(details, list):
            return [item for item in details if isinstance(item, dict)]
    return []


def _print_endpoint(label: str, status: int, payload: dict[str, Any]) -> None:
    results = payload.get("results")
    if isinstance(results, list):
        size = f"list/{len(results)}"
    elif isinstance(results, dict):
        size = f"dict/{len(results)}"
    else:
        size = type(results).__name__
    extra = ""
    if status != 200:
        extra = f" error={payload.get('error') or payload.get('http_status')}"
    print(f"  {status} {label}: results={size}{extra}")


def _summarize_device_inventory(devices: list[dict[str, Any]]) -> None:
    keys = Counter()
    online = 0
    for device in devices:
        keys.update(device.keys())
        if device.get("is_online"):
            online += 1
    print(f"devices: {len(devices)} online: {online}")
    print("device inventory fields (count present):")
    for key, count in keys.most_common():
        print(f"  {key}: {count}/{len(devices)}")

    activity_keys = (
        "is_online",
        "last_seen",
        "active_start_time",
        "detected_interface",
        "online_interfaces",
        "host_src",
        "dhcp_lease_status",
        "dhcp_lease_expire",
    )
    sample = next((d for d in devices if d.get("is_online")), devices[0] if devices else {})
    print("sample online device activity fields:")
    for key in activity_keys:
        if key in sample:
            print(f"  {key}: {sample.get(key)}")
    print(
        "  identity:",
        sample.get("hostname") or sample.get("mac"),
        sample.get("ipv4_address"),
        sample.get("mac"),
    )


def _aggregate_activity(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_mac: dict[str, dict[str, Any]] = {}
    for row in rows:
        mac = str(row.get("srcmac") or "").lower()
        if not mac:
            continue
        srcaddr = row.get("srcaddr") or row.get("saddr")
        current = by_mac.setdefault(
            mac,
            {
                "srcmac": mac,
                "srcaddr": srcaddr,
                "resolved": row.get("resolved"),
                "sessions": 0,
                "sentbyte": 0,
                "rcvdbyte": 0,
                "tx_bandwidth": 0,
                "rx_bandwidth": 0,
                "apps": Counter(),
            },
        )
        current["sessions"] += int(row.get("sessions") or 1)
        current["sentbyte"] += int(row.get("sentbyte") or 0)
        current["rcvdbyte"] += int(row.get("rcvdbyte") or 0)
        current["tx_bandwidth"] += int(row.get("tx_bandwidth") or 0)
        current["rx_bandwidth"] += int(row.get("rx_bandwidth") or 0)
        if srcaddr:
            current["srcaddr"] = srcaddr
        if row.get("resolved"):
            current["resolved"] = row.get("resolved")
        for app in row.get("apps") or []:
            if isinstance(app, dict) and app.get("name"):
                current["apps"][str(app["name"])] += int(app.get("count") or 1)
    ranked = sorted(
        by_mac.values(),
        key=lambda item: item["tx_bandwidth"] + item["rx_bandwidth"],
        reverse=True,
    )
    return ranked


def _print_activity(title: str, rows: list[dict[str, Any]], limit: int = 8) -> None:
    ranked = _aggregate_activity(rows)
    print(f"{title}: {len(rows)} rows, {len(ranked)} source MACs")
    if rows:
        print("  row fields:", ", ".join(sorted(rows[0])))
    for item in ranked[:limit]:
        apps = ", ".join(name for name, _count in item["apps"].most_common(3)) or "-"
        print(
            "  {mac} {ip} {name} sess={sess} tx={tx}B rx={rx}B "
            "tx_bw={txbw} rx_bw={rxbw} apps={apps}".format(
                mac=item["srcmac"],
                ip=item.get("srcaddr") or "-",
                name=item.get("resolved") or "-",
                sess=item["sessions"],
                tx=item["sentbyte"],
                rx=item["rcvdbyte"],
                txbw=item["tx_bandwidth"],
                rxbw=item["rx_bandwidth"],
                apps=apps,
            )
        )


async def main() -> None:
    host = os.environ.get("FGT_HOST", "192.168.1.230")
    token = os.environ["FGT_TOKEN"]
    vdom = os.environ.get("FGT_VDOM", "HOME")

    async with aiohttp.ClientSession() as session:
        status, payload = await fgt_get(
            session, host, token, "monitor/system/status", vdom
        )
        print("version:", payload.get("version"), "serial:", payload.get("serial"), "http:", status)

        _status, vdoms = await fgt_get(session, host, token, "cmdb/system/vdom", vdom)
        print("vdoms:", [v["name"] for v in vdoms.get("results", []) if isinstance(v, dict)])

        _status, resources = await fgt_get(
            session, host, token, "monitor/system/resource/usage", vdom
        )
        res = resources.get("results", {})
        if isinstance(res, dict):
            print("cpu:", resource_current(res, "cpu"), "mem:", resource_current(res, "mem"))
            print("sessions:", resource_current(res, "session"))

        _status, ifaces = await fgt_get(
            session, host, token, "monitor/system/interface", vdom
        )
        linked = [
            name
            for name, iface in (ifaces.get("results") or {}).items()
            if isinstance(iface, dict) and iface.get("link")
        ]
        print("linked interfaces:", linked)

        print("\nActivity-related endpoints:")
        probes = [
            ("monitor/user/device/query", None),
            ("monitor/fortiview/realtime-statistics", {"report_by": "source"}),
            ("monitor/fortiview/historical-statistics", {"report_by": "source"}),
            ("monitor/firewall/sessions", {"count": 20, "summary": "true"}),
            ("monitor/system/dhcp", None),
            ("monitor/network/arp", None),
            ("monitor/user/firewall", None),
            ("monitor/user/info/query", None),
            ("monitor/wifi/client", None),
            ("monitor/vpn/ssl", None),
            ("monitor/user/device/stats", None),
            ("monitor/system/traffic-history/interface", {"interface": linked[0]} if linked else None),
            ("monitor/system/traffic-history/top-applications", None),
        ]
        probe_payloads: dict[str, dict[str, Any]] = {}
        for path, params in probes:
            http_status, data = await fgt_get(session, host, token, path, vdom, params)
            probe_payloads[path] = data
            _print_endpoint(path, http_status, data)

        devices = _results_list(probe_payloads["monitor/user/device/query"])
        print("\nDevice inventory:")
        _summarize_device_inventory(devices)

        fortiview_rows = _results_list(probe_payloads["monitor/fortiview/realtime-statistics"])
        print("\nFortiView realtime (best per-device activity source):")
        _print_activity("fortiview", fortiview_rows)

        session_rows = _results_list(probe_payloads["monitor/firewall/sessions"])
        summary = (probe_payloads["monitor/firewall/sessions"].get("results") or {})
        if isinstance(summary, dict) and isinstance(summary.get("summary"), dict):
            print("\nFirewall session summary:", summary["summary"])
        print("Firewall sessions (sample, not full table):")
        _print_activity("sessions", session_rows, limit=5)

        dhcp = _results_list(probe_payloads["monitor/system/dhcp"])
        arp = _results_list(probe_payloads["monitor/network/arp"])
        print(f"\nDHCP leases: {len(dhcp)}  ARP entries: {len(arp)}")
        if dhcp:
            print("  dhcp fields:", ", ".join(sorted(dhcp[0])))
        if arp:
            print("  arp fields:", ", ".join(sorted(arp[0])))

        hist = probe_payloads["monitor/fortiview/historical-statistics"].get("results")
        hist_rows = _results_list({"results": hist}) if hist is not None else []
        print(f"FortiView historical rows: {len(hist_rows)}")

        by_iface: dict[str, int] = defaultdict(int)
        for device in devices:
            if device.get("is_online"):
                by_iface[str(device.get("detected_interface") or "unknown")] += 1
        print("online devices by detected_interface:", dict(by_iface))


if __name__ == "__main__":
    asyncio.run(main())
