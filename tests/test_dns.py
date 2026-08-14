"""Tests for reverse DNS helpers."""

from __future__ import annotations

import socket
from unittest.mock import AsyncMock

import pytest

from custom_components.fortigate import dns


def test_is_valid_ipv4() -> None:
    assert dns._is_valid_ipv4("192.168.1.1") is True
    assert dns._is_valid_ipv4("not-an-ip") is False
    assert dns._is_valid_ipv4("::1") is False


def test_lookup_ptr_sync_success(monkeypatch) -> None:
    monkeypatch.setattr(socket, "gethostbyaddr", lambda _ip: ("host.example.com.", [], []))
    assert dns._lookup_ptr_sync("192.168.1.10") == "host.example.com"


def test_lookup_ptr_sync_failures(monkeypatch) -> None:
    monkeypatch.setattr(
        socket,
        "gethostbyaddr",
        lambda _ip: (_ for _ in ()).throw(socket.gaierror("fail")),
    )
    assert dns._lookup_ptr_sync("192.168.1.10") is None

    monkeypatch.setattr(socket, "gethostbyaddr", lambda ip: (ip, [], []))
    assert dns._lookup_ptr_sync("192.168.1.10") is None

    monkeypatch.setattr(socket, "gethostbyaddr", lambda _ip: ("", [], []))
    assert dns._lookup_ptr_sync("192.168.1.10") is None


async def test_async_lookup_ptr(hass) -> None:
    assert await dns.async_lookup_ptr(hass, "invalid") is None

    hass.async_add_executor_job = AsyncMock(return_value="resolved.local")
    assert await dns.async_lookup_ptr(hass, "192.168.1.20") == "resolved.local"

    hass.async_add_executor_job = AsyncMock(side_effect=OSError("boom"))
    assert await dns.async_lookup_ptr(hass, "192.168.1.21") is None
