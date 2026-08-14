#!/usr/bin/env python3
"""Smoke test FortiGate REST endpoints against a live firewall."""

from __future__ import annotations

import asyncio
import os

import aiohttp


async def fgt_get(
    session: aiohttp.ClientSession,
    host: str,
    token: str,
    path: str,
    vdom: str = "root",
) -> dict:
    url = f"https://{host}/api/v2/{path}"
    headers = {"Authorization": f"Bearer {token}"}
    async with session.get(url, headers=headers, params={"vdom": vdom}, ssl=False) as resp:
        resp.raise_for_status()
        return await resp.json()


def resource_current(resources: dict, key: str):
    entry = resources.get(key)
    if isinstance(entry, list) and entry:
        return entry[0].get("current")
    return None


async def main() -> None:
    host = os.environ.get("FGT_HOST", "192.168.1.230")
    token = os.environ["FGT_TOKEN"]
    vdom = os.environ.get("FGT_VDOM", "root")

    async with aiohttp.ClientSession() as session:
        status = await fgt_get(session, host, token, "monitor/system/status", vdom)
        print("version:", status.get("version"), "serial:", status.get("serial"))

        vdoms = await fgt_get(session, host, token, "cmdb/system/vdom", vdom)
        print("vdoms:", [v["name"] for v in vdoms.get("results", [])])

        resources = await fgt_get(session, host, token, "monitor/system/resource/usage", vdom)
        res = resources.get("results", {})
        print("cpu:", resource_current(res, "cpu"), "mem:", resource_current(res, "mem"))
        print("sessions:", resource_current(res, "session"))

        ifaces = await fgt_get(
            session, host, token, "monitor/system/interface", vdom
        )
        linked = [
            name
            for name, iface in ifaces.get("results", {}).items()
            if iface.get("link")
        ]
        print("linked interfaces:", linked)

        devices = await fgt_get(session, host, token, "monitor/user/device/query", vdom)
        results = devices.get("results", [])
        sample_mac = results[0].get("mac") if results else None
        print("devices:", len(results), "sample mac field:", sample_mac)


if __name__ == "__main__":
    asyncio.run(main())
