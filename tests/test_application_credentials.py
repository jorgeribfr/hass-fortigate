"""Tests for FortiGate application credentials platform."""

from __future__ import annotations

from custom_components.fortigate.application_credentials import (
    async_get_description_placeholders,
)


async def test_async_get_description_placeholders(hass) -> None:
    placeholders = await async_get_description_placeholders(hass)
    assert placeholders == {
        "more_info_url": "https://github.com/jorgeribfr/hass-fortigate",
    }