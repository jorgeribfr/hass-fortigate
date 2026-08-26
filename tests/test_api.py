"""Tests for FortiGate API client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

from custom_components.fortigate.api import (
    FortiGateAPI,
    FortiGateAPIError,
    FortiGateAuthError,
    FortiGateConnectionError,
)


def _mock_response(
    *,
    status: int = 200,
    json_data=None,
    raise_status: bool = False,
) -> AsyncMock:
    response = AsyncMock()
    response.status = status
    response.json = AsyncMock(return_value=json_data)
    response.__aenter__ = AsyncMock(return_value=response)
    response.__aexit__ = AsyncMock(return_value=None)
    if raise_status:
        response.raise_for_status.side_effect = aiohttp.ClientResponseError(
            request_info=MagicMock(),
            history=(),
            status=status,
        )
    else:
        response.raise_for_status = MagicMock()
    return response


@pytest.fixture
def session() -> MagicMock:
    return MagicMock()


@pytest.fixture
def api(session: MagicMock) -> FortiGateAPI:
    return FortiGateAPI(session, "192.168.1.1", 443, "token", "root", False)


async def test_async_get_success(api: FortiGateAPI, session: MagicMock) -> None:
    session.get.return_value = _mock_response(json_data={"status": "success", "results": []})
    data = await api.async_get("monitor/system/status")
    assert data["status"] == "success"


async def test_async_get_unauthorized(api: FortiGateAPI, session: MagicMock) -> None:
    session.get.return_value = _mock_response(status=401)
    with pytest.raises(FortiGateAuthError):
        await api.async_get("monitor/system/status")


async def test_async_get_client_error(api: FortiGateAPI, session: MagicMock) -> None:
    session.get.side_effect = aiohttp.ClientConnectionError("offline")
    with pytest.raises(FortiGateConnectionError):
        await api.async_get("monitor/system/status")


async def test_async_get_non_object_json(api: FortiGateAPI, session: MagicMock) -> None:
    session.get.return_value = _mock_response(json_data=["bad"])
    with pytest.raises(FortiGateAPIError):
        await api.async_get("monitor/system/status")


async def test_async_get_api_error_status(api: FortiGateAPI, session: MagicMock) -> None:
    session.get.return_value = _mock_response(json_data={"status": "error", "http_status": 500})
    with pytest.raises(FortiGateAPIError):
        await api.async_get("monitor/system/status")


async def test_async_list_vdoms(api: FortiGateAPI, session: MagicMock) -> None:
    session.get.return_value = _mock_response(
        json_data={"results": [{"name": "root"}, {"name": "HOME"}, "bad"]}
    )
    assert await api.async_list_vdoms() == ["root", "HOME"]

    session.get.return_value = _mock_response(json_data={"results": "bad"})
    assert await api.async_list_vdoms() == []


async def test_async_list_vdom_choices(api: FortiGateAPI, session: MagicMock) -> None:
    session.get.return_value = _mock_response(
        json_data={
            "results": [
                {"name": "root", "short-name": "root"},
                {"name": "HOME", "short-name": "home"},
                {"short-name": "missing-name"},
                "bad",
            ]
        }
    )
    choices = await api.async_list_vdom_choices()
    assert choices["HOME"] == "HOME (home)"
    assert choices["root"] == "root"


async def test_async_list_vdom_choices_without_short_name(
    api: FortiGateAPI, session: MagicMock
) -> None:
    session.get.return_value = _mock_response(
        json_data={"results": [{"name": "root"}]}
    )
    assert await api.async_list_vdom_choices() == {"root": "root"}


async def test_async_list_vdom_choices_invalid_results(
    api: FortiGateAPI, session: MagicMock
) -> None:
    session.get.return_value = _mock_response(json_data={"results": "bad"})
    assert await api.async_list_vdom_choices() == {}


async def test_async_list_interfaces_includes_vlans_and_aggregates(
    api: FortiGateAPI, session: MagicMock
) -> None:
    session.get.return_value = _mock_response(
        json_data={"results": {"agg0": {"name": "agg0", "link": True}}}
    )
    result = await api.async_list_interfaces()
    assert "agg0" in result
    params = session.get.call_args.kwargs["params"]
    assert params["include_vlan"] == "true"
    assert params["include_aggregate"] == "true"


async def test_async_list_interfaces_dict_and_list(
    api: FortiGateAPI, session: MagicMock
) -> None:
    session.get.return_value = _mock_response(
        json_data={"results": {"port1": {"name": "port1", "link": True}}}
    )
    assert "port1" in await api.async_list_interfaces()

    session.get.return_value = _mock_response(
        json_data={"results": [{"name": "port2", "link": False}, {"link": True}]}
    )
    assert "port2" in await api.async_list_interfaces()

    session.get.return_value = _mock_response(json_data={"results": None})
    assert await api.async_list_interfaces() == {}


async def test_async_list_interface_choices(api: FortiGateAPI, session: MagicMock) -> None:
    session.get.side_effect = [
        _mock_response(
            json_data={
                "results": {
                    "up1": {"name": "up1", "link": True, "ip": "10.0.0.1"},
                    "agg0": {"name": "agg0", "link": True},
                    "down1": {"name": "down1", "link": False},
                }
            }
        ),
        _mock_response(
            json_data={
                "results": [
                    {"name": "up1", "type": "physical"},
                    {"name": "agg0", "type": "aggregate", "alias": "LAG"},
                ]
            }
        ),
    ]
    linked = await api.async_list_interface_choices(linked_only=True)
    assert "up1" in linked
    assert "agg0" in linked
    assert "aggregate" in linked["agg0"]
    assert "down1" not in linked

    session.get.side_effect = [
        _mock_response(json_data={"results": {"down1": {"name": "down1", "link": False}}}),
        _mock_response(json_data={"status": "error"}),
    ]
    fallback = await api.async_list_interface_choices(linked_only=True)
    assert "down1" in fallback

    session.get.side_effect = [
        _mock_response(json_data={"results": {"port1": {"name": "port1", "link": True}}}),
        _mock_response(json_data={"results": []}),
    ]
    all_ifaces = await api.async_list_interface_choices(linked_only=False)
    assert "port1" in all_ifaces
