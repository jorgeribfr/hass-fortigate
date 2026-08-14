"""FortiGate REST API client."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .const import REST_TIMEOUT

_LOGGER = logging.getLogger(__name__)


class FortiGateAPIError(Exception):
    """Base FortiGate API error."""


class FortiGateAuthError(FortiGateAPIError):
    """Authentication failed."""


class FortiGateConnectionError(FortiGateAPIError):
    """Connection failed."""


class FortiGateAPI:
    """Async FortiGate monitor API wrapper."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        token: str,
        vdom: str,
        verify_ssl: bool,
    ) -> None:
        self._session = session
        self._host = host
        self._port = port
        self._token = token
        self._vdom = vdom
        self._verify_ssl = verify_ssl

    async def async_get(
        self, path: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Perform a GET request against the FortiGate REST API."""
        url = f"https://{self._host}:{self._port}/api/v2/{path}"
        headers = {"Authorization": f"Bearer {self._token}"}
        query: dict[str, Any] = {"vdom": self._vdom}
        if params:
            query.update(params)

        try:
            async with self._session.get(
                url,
                headers=headers,
                params=query,
                ssl=self._verify_ssl,
                timeout=aiohttp.ClientTimeout(total=REST_TIMEOUT),
            ) as response:
                if response.status == 401:
                    raise FortiGateAuthError("Unauthorized")
                response.raise_for_status()
                data = await response.json()
                if not isinstance(data, dict):
                    raise FortiGateAPIError("Unexpected non-object JSON response")
                if data.get("status") == "error":
                    raise FortiGateAPIError(
                        f"API error {data.get('http_status', 'unknown')}: {path}"
                    )
                return data
        except FortiGateAuthError:
            raise
        except aiohttp.ClientError as err:
            _LOGGER.debug("FortiGate request failed for %s: %s", path, err)
            raise FortiGateConnectionError(str(err)) from err

    async def async_list_vdoms(self) -> list[str]:
        """Return VDOM names available on the firewall."""
        data = await self.async_get("cmdb/system/vdom")
        results = data.get("results", [])
        if not isinstance(results, list):
            return []
        return [item["name"] for item in results if isinstance(item, dict) and item.get("name")]

    async def async_list_interfaces(self) -> dict[str, dict[str, Any]]:
        """Return interface map keyed by interface name."""
        data = await self.async_get(
            "monitor/system/interface",
            params={"include_vlan": "true"},
        )
        results = data.get("results", {})
        if isinstance(results, dict):
            return {name: iface for name, iface in results.items() if isinstance(iface, dict)}
        if isinstance(results, list):
            return {
                iface["name"]: iface
                for iface in results
                if isinstance(iface, dict) and iface.get("name")
            }
        return {}
