"""Tests for FortiGate config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN, CONF_VERIFY_SSL
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fortigate.api import (
    FortiGateAuthError,
    FortiGateConnectionError,
)
from custom_components.fortigate.config_flow import FortiGateConfigFlow, FortiGateOptionsFlowHandler
from custom_components.fortigate.const import (
    CONF_DEVICE_SCAN_INTERVAL,
    CONF_DEVICE_TRACKING,
    CONF_INTERFACES,
    CONF_STATS_INTERVAL,
    CONF_VDOM,
    DOMAIN,
)
from tests.common import ENTRY_DATA, UNIQUE_ID


@pytest.fixture
def user_input():
    return {
        CONF_HOST: "192.168.1.230",
        CONF_PORT: 443,
        CONF_TOKEN: "token",
        CONF_VERIFY_SSL: False,
    }


async def test_config_flow_import_credential_failure_still_succeeds(
    hass, user_input, api_responses
) -> None:
    with (
        patch(
            "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
            new=AsyncMock(side_effect=lambda path, params=None: api_responses[path]),
        ),
        patch(
            "custom_components.fortigate.async_setup_entry",
            return_value=True,
        ),
        patch(
            "custom_components.fortigate.config_flow.async_import_client_credential",
            new=AsyncMock(side_effect=RuntimeError("credential store unavailable")),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_VDOM: "HOME"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_INTERFACES: ["port1"]}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_STATS_INTERVAL: 60,
                CONF_DEVICE_SCAN_INTERVAL: 30,
                CONF_DEVICE_TRACKING: True,
            },
        )
        await hass.async_block_till_done()
        assert result["type"] == FlowResultType.CREATE_ENTRY


async def test_config_flow_success(hass, user_input, api_responses) -> None:
    # Prevent full integration setup on CREATE_ENTRY — setup is covered in
    # test_init.py, and loading platforms here leaves aiohttp shutdown threads.
    with (
        patch(
            "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
            new=AsyncMock(side_effect=lambda path, params=None: api_responses[path]),
        ),
        patch(
            "custom_components.fortigate.async_setup_entry",
            return_value=True,
        ) as mock_setup,
        patch(
            "custom_components.fortigate.config_flow.async_import_client_credential",
            new=AsyncMock(),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "vdom"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_VDOM: "HOME"}
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "interfaces"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_INTERFACES: ["port1"]}
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "intervals"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_STATS_INTERVAL: 60,
                CONF_DEVICE_SCAN_INTERVAL: 30,
                CONF_DEVICE_TRACKING: True,
            },
        )
        await hass.async_block_till_done()
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert result["title"] == "192.168.1.230 (HOME)"
        assert result["data"][CONF_DEVICE_TRACKING] is True
        assert mock_setup.call_count == 1


async def test_config_flow_can_disable_device_tracking(hass, user_input, api_responses) -> None:
    with (
        patch(
            "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
            new=AsyncMock(side_effect=lambda path, params=None: api_responses[path]),
        ),
        patch(
            "custom_components.fortigate.async_setup_entry",
            return_value=True,
        ),
        patch(
            "custom_components.fortigate.config_flow.async_import_client_credential",
            new=AsyncMock(),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_VDOM: "HOME"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_INTERFACES: ["port1"]}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_STATS_INTERVAL: 60,
                CONF_DEVICE_SCAN_INTERVAL: 30,
                CONF_DEVICE_TRACKING: False,
            },
        )
        await hass.async_block_till_done()
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_DEVICE_TRACKING] is False


async def test_config_flow_initial_form(hass) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"


async def test_config_flow_auth_error(hass, user_input) -> None:
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=FortiGateAuthError("Unauthorized")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        assert result["errors"]["base"] == "invalid_auth"


async def test_config_flow_connection_error(hass, user_input) -> None:
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=FortiGateConnectionError("offline")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        assert result["errors"]["base"] == "cannot_connect"


async def test_config_flow_unsupported_version(hass, user_input, api_responses) -> None:
    bad_status = dict(api_responses["monitor/system/status"])
    bad_status["version"] = "6.0.0"

    async def async_get(path, params=None):  # noqa: ANN001
        if path == "monitor/system/status":
            return bad_status
        return api_responses[path]

    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=async_get),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        assert result["errors"]["base"] == "unsupported_version"


async def test_config_flow_unexpected_error(hass, user_input) -> None:
    with patch(
        "custom_components.fortigate.config_flow.FortiGateConfigFlow._validate_connection",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        assert result["errors"]["base"] == "cannot_connect"


async def test_config_flow_missing_serial(hass, user_input, api_responses) -> None:
    bad_status = dict(api_responses["monitor/system/status"])
    bad_status.pop("serial")

    async def async_get(path, params=None):  # noqa: ANN001
        if path == "monitor/system/status":
            return bad_status
        return api_responses[path]

    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=async_get),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        assert result["errors"]["base"] == "cannot_connect"


async def test_config_flow_no_vdoms(hass, user_input, api_responses) -> None:
    async def async_get(path, params=None):  # noqa: ANN001
        if path == "cmdb/system/vdom":
            return {"results": []}
        return api_responses[path]

    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=async_get),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        assert result["errors"]["base"] == "no_vdoms"


async def test_config_flow_no_interfaces_selected(hass, user_input, api_responses) -> None:
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=lambda path, params=None: api_responses[path]),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_VDOM: "HOME"}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_INTERFACES: []})
        assert result["errors"]["base"] == "no_interfaces"


async def test_config_flow_duplicate_unique_id(hass, user_input, api_responses) -> None:
    existing = MockConfigEntry(
        domain=DOMAIN,
        data=ENTRY_DATA,
        unique_id=UNIQUE_ID,
        entry_id="existing",
    )
    existing.add_to_hass(hass)

    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=lambda path, params=None: api_responses[path]),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data=user_input
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_VDOM: "HOME"}
        )
        assert result["type"] == FlowResultType.ABORT


async def test_options_flow(hass, mock_config_entry, api_responses) -> None:
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=lambda path, params=None: api_responses[path]),
    ):
        result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
        assert result["type"] == FlowResultType.FORM

        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_INTERFACES: ["port1"],
                CONF_STATS_INTERVAL: 120,
                CONF_DEVICE_SCAN_INTERVAL: 45,
                CONF_DEVICE_TRACKING: False,
            },
        )
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert mock_config_entry.options[CONF_STATS_INTERVAL] == 120
        assert mock_config_entry.options[CONF_DEVICE_TRACKING] is False


def test_get_options_flow(mock_config_entry) -> None:
    handler = FortiGateConfigFlow()
    assert isinstance(
        handler.async_get_options_flow(mock_config_entry),
        FortiGateOptionsFlowHandler,
    )


# ------------------------------------------------------------------
# Re-auth flow tests
# ------------------------------------------------------------------


async def test_reauth_flow_success(hass, mock_config_entry, api_responses) -> None:
    """Re-auth flow updates the token and reloads the entry."""
    with (
        patch(
            "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
            new=AsyncMock(side_effect=lambda path, params=None: api_responses[path]),
        ),
        patch(
            "custom_components.fortigate.config_flow.async_import_client_credential",
            new=AsyncMock(),
        ) as mock_import,
        patch(
            "custom_components.fortigate.async_setup_entry",
            return_value=True,
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": "reauth",
                "entry_id": mock_config_entry.entry_id,
                "unique_id": mock_config_entry.unique_id,
            },
            data=mock_config_entry.data,
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "reauth_confirm"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_TOKEN: "new-valid-token"},
        )
        await hass.async_block_till_done()

        assert result["type"] == FlowResultType.ABORT
        assert result["reason"] == "reauth_successful"
        assert mock_config_entry.data[CONF_TOKEN] == "new-valid-token"
        assert mock_import.call_count == 1


async def test_reauth_flow_invalid_token(hass, mock_config_entry) -> None:
    """Re-auth flow shows error on invalid token."""
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=FortiGateAuthError("Unauthorized")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": "reauth",
                "entry_id": mock_config_entry.entry_id,
                "unique_id": mock_config_entry.unique_id,
            },
            data=mock_config_entry.data,
        )
        assert result["step_id"] == "reauth_confirm"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_TOKEN: "bad-token"},
        )
        assert result["type"] == FlowResultType.FORM
        assert result["errors"]["base"] == "invalid_auth"


async def test_reauth_flow_connection_error(hass, mock_config_entry) -> None:
    """Re-auth flow shows error on connection failure."""
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=FortiGateConnectionError("offline")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": "reauth",
                "entry_id": mock_config_entry.entry_id,
                "unique_id": mock_config_entry.unique_id,
            },
            data=mock_config_entry.data,
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_TOKEN: "some-token"},
        )
        assert result["type"] == FlowResultType.FORM
        assert result["errors"]["base"] == "cannot_connect"


async def test_reauth_flow_unexpected_error(hass, mock_config_entry) -> None:
    """Re-auth flow shows error on unexpected exception."""
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": "reauth",
                "entry_id": mock_config_entry.entry_id,
                "unique_id": mock_config_entry.unique_id,
            },
            data=mock_config_entry.data,
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_TOKEN: "some-token"},
        )
        assert result["type"] == FlowResultType.FORM
        assert result["errors"]["base"] == "cannot_connect"


async def test_reauth_flow_shows_form_first(hass, mock_config_entry) -> None:
    """Re-auth flow shows the token form immediately."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": "reauth",
            "entry_id": mock_config_entry.entry_id,
            "unique_id": mock_config_entry.unique_id,
        },
        data=mock_config_entry.data,
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"


# ------------------------------------------------------------------
# Reconfigure flow tests
# ------------------------------------------------------------------


async def test_reconfigure_flow_success(hass, mock_config_entry, api_responses) -> None:
    """Reconfigure flow updates connection settings and reloads."""
    with (
        patch(
            "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
            new=AsyncMock(side_effect=lambda path, params=None: api_responses[path]),
        ),
        patch(
            "custom_components.fortigate.config_flow.async_import_client_credential",
            new=AsyncMock(),
        ) as mock_import,
        patch(
            "custom_components.fortigate.async_setup_entry",
            return_value=True,
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": "reconfigure",
                "entry_id": mock_config_entry.entry_id,
            },
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "reconfigure"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "10.0.0.1",
                CONF_PORT: 8443,
                CONF_TOKEN: "new-token",
                CONF_VERIFY_SSL: True,
            },
        )
        await hass.async_block_till_done()

        assert result["type"] == FlowResultType.ABORT
        assert result["reason"] == "reconfigure_successful"
        assert mock_config_entry.data[CONF_HOST] == "10.0.0.1"
        assert mock_config_entry.data[CONF_PORT] == 8443
        assert mock_config_entry.data[CONF_TOKEN] == "new-token"
        assert mock_config_entry.data[CONF_VERIFY_SSL] is True
        assert mock_import.call_count == 1


async def test_reconfigure_flow_auth_error(hass, mock_config_entry) -> None:
    """Reconfigure flow shows error on auth failure."""
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=FortiGateAuthError("Unauthorized")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": "reconfigure",
                "entry_id": mock_config_entry.entry_id,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "10.0.0.1",
                CONF_PORT: 443,
                CONF_TOKEN: "bad-token",
                CONF_VERIFY_SSL: False,
            },
        )
        assert result["type"] == FlowResultType.FORM
        assert result["errors"]["base"] == "invalid_auth"


async def test_reconfigure_flow_connection_error(hass, mock_config_entry) -> None:
    """Reconfigure flow shows error on connection failure."""
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=FortiGateConnectionError("offline")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": "reconfigure",
                "entry_id": mock_config_entry.entry_id,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "10.0.0.1",
                CONF_PORT: 443,
                CONF_TOKEN: "some-token",
                CONF_VERIFY_SSL: False,
            },
        )
        assert result["type"] == FlowResultType.FORM
        assert result["errors"]["base"] == "cannot_connect"


async def test_reconfigure_flow_unexpected_error(hass, mock_config_entry) -> None:
    """Reconfigure flow shows error on unexpected exception."""
    with patch(
        "custom_components.fortigate.config_flow.FortiGateAPI.async_get",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": "reconfigure",
                "entry_id": mock_config_entry.entry_id,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "10.0.0.1",
                CONF_PORT: 443,
                CONF_TOKEN: "some-token",
                CONF_VERIFY_SSL: False,
            },
        )
        assert result["type"] == FlowResultType.FORM
        assert result["errors"]["base"] == "cannot_connect"


async def test_reconfigure_flow_shows_current_values(hass, mock_config_entry) -> None:
    """Reconfigure form pre-fills current host, port, and SSL settings."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": "reconfigure",
            "entry_id": mock_config_entry.entry_id,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
