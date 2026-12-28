"""Config flow for FortiGate."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from awesomeversion import AwesomeVersion

from homeassistant.components.application_credentials import (
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    FortiGateAPI,
    FortiGateAuthError,
    FortiGateConnectionError,
)
from .const import (
    CONF_DEVICE_SCAN_INTERVAL,
    CONF_DEVICE_TRACKING,
    CONF_INTERFACES,
    CONF_STATS_INTERVAL,
    CONF_VDOM,
    DEFAULT_DEVICE_SCAN_INTERVAL,
    DEFAULT_DEVICE_TRACKING,
    DEFAULT_HOST,
    DEFAULT_PORT,
    DEFAULT_STATS_INTERVAL,
    DEFAULT_VDOM,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    MINIMUM_SUPPORTED_VERSION,
)

_LOGGER = logging.getLogger(__name__)


def _build_api(
    hass: HomeAssistant,
    data: dict[str, Any],
    *,
    vdom: str | None = None,
) -> FortiGateAPI:
    """Build an API client using Home Assistant's shared aiohttp session.

    Always use the default HA session. Per-request SSL verification is handled
    by FortiGateAPI via the ``ssl=`` argument — creating a separate
    verify_ssl=False session leaves aiohttp ``_run_safe_shutdown_loop`` threads
    that fail pytest-homeassistant cleanup.
    """
    verify_ssl = data[CONF_VERIFY_SSL]
    return FortiGateAPI(
        async_get_clientsession(hass),
        data[CONF_HOST],
        data[CONF_PORT],
        data[CONF_TOKEN],
        vdom or data.get(CONF_VDOM, DEFAULT_VDOM),
        verify_ssl,
    )


class FortiGateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle FortiGate config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._serial: str | None = None
        self._vdom_choices: dict[str, str] = {}

    # ------------------------------------------------------------------
    # Initial user setup
    # ------------------------------------------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
                        vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port,
                        vol.Required(CONF_TOKEN): str,
                        vol.Optional(CONF_VERIFY_SSL, default=DEFAULT_VERIFY_SSL): bool,
                    }
                ),
            )

        self._data = user_input
        errors: dict[str, str] = {}

        try:
            status, vdom_choices = await self._validate_connection()
        except FortiGateAuthError:
            errors["base"] = "invalid_auth"
        except FortiGateConnectionError:
            errors["base"] = "cannot_connect"
        except ValueError:
            errors["base"] = "unsupported_version"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error validating FortiGate")
            errors["base"] = "cannot_connect"
        else:
            self._serial = status.get("serial")
            self._vdom_choices = vdom_choices
            if not self._serial:
                errors["base"] = "cannot_connect"
            elif not self._vdom_choices:
                errors["base"] = "no_vdoms"
            else:
                return await self.async_step_vdom()

        return self.async_show_form(step_id="user", data_schema=self._user_schema(), errors=errors)

    async def async_step_vdom(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="vdom",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_VDOM): vol.In(self._vdom_choices),
                    }
                ),
            )

        self._data[CONF_VDOM] = user_input[CONF_VDOM]
        await self.async_set_unique_id(f"{self._serial}_{self._data[CONF_VDOM]}")
        self._abort_if_unique_id_configured()
        return await self.async_step_interfaces()

    async def async_step_interfaces(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        api = _build_api(self.hass, self._data)
        linked = await api.async_list_interface_choices(linked_only=True)

        if user_input is None:
            return self.async_show_form(
                step_id="interfaces",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_INTERFACES): cv.multi_select(linked),
                    }
                ),
            )

        if not user_input.get(CONF_INTERFACES):
            return self.async_show_form(
                step_id="interfaces",
                data_schema=vol.Schema(
                    {vol.Required(CONF_INTERFACES): cv.multi_select(linked)}
                ),
                errors={"base": "no_interfaces"},
            )

        self._data[CONF_INTERFACES] = user_input[CONF_INTERFACES]
        return await self.async_step_intervals()

    async def async_step_intervals(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="intervals",
                data_schema=vol.Schema(
                    {
                        vol.Required(
                            CONF_DEVICE_TRACKING, default=DEFAULT_DEVICE_TRACKING
                        ): bool,
                        vol.Required(CONF_STATS_INTERVAL, default=DEFAULT_STATS_INTERVAL): vol.All(
                            cv.positive_int, vol.Range(min=10, max=3600)
                        ),
                        vol.Required(
                            CONF_DEVICE_SCAN_INTERVAL, default=DEFAULT_DEVICE_SCAN_INTERVAL
                        ): vol.All(cv.positive_int, vol.Range(min=10, max=3600)),
                    }
                ),
            )

        self._data.update(user_input)
        await self._async_import_credential(self._data)
        host = self._data[CONF_HOST]
        vdom = self._data[CONF_VDOM]
        return self.async_create_entry(title=f"{host} ({vdom})", data=self._data)

    # ------------------------------------------------------------------
    # Re-authentication (triggered when API token becomes invalid)
    # ------------------------------------------------------------------

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when the API token is invalid."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user enter a new API token."""
        errors: dict[str, str] = {}

        if user_input is not None:
            reauth_entry = self._get_reauth_entry()
            data = {**reauth_entry.data, CONF_TOKEN: user_input[CONF_TOKEN]}
            try:
                api = _build_api(self.hass, data)
                await api.async_get("monitor/system/status")
            except FortiGateAuthError:
                errors["base"] = "invalid_auth"
            except FortiGateConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during FortiGate re-auth")
                errors["base"] = "cannot_connect"
            else:
                await self._async_import_credential(data)
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data=data,
                    reason="reauth_successful",
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}),
            errors=errors,
        )

    # ------------------------------------------------------------------
    # Reconfigure (change host / port / token / SSL)
    # ------------------------------------------------------------------

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow the user to change connection settings."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            data = {**reconfigure_entry.data, **user_input}
            try:
                api = _build_api(
                    self.hass, data, vdom=data.get(CONF_VDOM, DEFAULT_VDOM)
                )
                await api.async_get("monitor/system/status")
            except FortiGateAuthError:
                errors["base"] = "invalid_auth"
            except FortiGateConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during FortiGate reconfigure")
                errors["base"] = "cannot_connect"
            else:
                await self._async_import_credential(data)
                return self.async_update_reload_and_abort(
                    reconfigure_entry, data=data
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_HOST,
                        default=reconfigure_entry.data.get(CONF_HOST, DEFAULT_HOST),
                    ): str,
                    vol.Required(
                        CONF_PORT,
                        default=reconfigure_entry.data.get(CONF_PORT, DEFAULT_PORT),
                    ): cv.port,
                    vol.Required(CONF_TOKEN): str,
                    vol.Optional(
                        CONF_VERIFY_SSL,
                        default=reconfigure_entry.data.get(
                            CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL
                        ),
                    ): bool,
                }
            ),
            errors=errors,
        )

    # ------------------------------------------------------------------
    # Options flow
    # ------------------------------------------------------------------

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):  # noqa: ANN001
        return FortiGateOptionsFlowHandler(config_entry)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _user_schema(self) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_HOST, default=self._data.get(CONF_HOST, DEFAULT_HOST)): str,
                vol.Required(CONF_PORT, default=self._data.get(CONF_PORT, DEFAULT_PORT)): cv.port,
                vol.Required(CONF_TOKEN, default=self._data.get(CONF_TOKEN, "")): str,
                vol.Optional(
                    CONF_VERIFY_SSL,
                    default=self._data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                ): bool,
            }
        )

    async def _validate_connection(self) -> tuple[dict[str, Any], dict[str, str]]:
        api = _build_api(self.hass, self._data, vdom=DEFAULT_VDOM)
        status = await api.async_get("monitor/system/status")
        version = status.get("version")
        if version and AwesomeVersion(str(version)) < AwesomeVersion(MINIMUM_SUPPORTED_VERSION):
            raise ValueError(f"Unsupported FortiOS version: {version}")

        vdom_choices = await api.async_list_vdom_choices()
        return status, vdom_choices

    async def _async_import_credential(self, data: dict[str, Any]) -> None:
        """Import the credential into the HA application credentials store."""
        try:
            await async_import_client_credential(
                self.hass,
                DOMAIN,
                ClientCredential(
                    client_id=data[CONF_HOST],
                    client_secret=data[CONF_TOKEN],
                ),
            )
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Could not import application credential", exc_info=True)


class FortiGateOptionsFlowHandler(OptionsFlow):
    """Handle FortiGate options."""

    def __init__(self, config_entry) -> None:  # noqa: ANN001
        super().__init__()
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._config_entry
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        api = _build_api(self.hass, entry.data)
        choices = await api.async_list_interface_choices(linked_only=False)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_INTERFACES,
                        default=entry.options.get(
                            CONF_INTERFACES, entry.data.get(CONF_INTERFACES, [])
                        ),
                    ): cv.multi_select(choices),
                    vol.Required(
                        CONF_DEVICE_TRACKING,
                        default=entry.options.get(
                            CONF_DEVICE_TRACKING,
                            entry.data.get(CONF_DEVICE_TRACKING, DEFAULT_DEVICE_TRACKING),
                        ),
                    ): bool,
                    vol.Required(
                        CONF_STATS_INTERVAL,
                        default=entry.options.get(
                            CONF_STATS_INTERVAL,
                            entry.data.get(CONF_STATS_INTERVAL, DEFAULT_STATS_INTERVAL),
                        ),
                    ): vol.All(cv.positive_int, vol.Range(min=10, max=3600)),
                    vol.Required(
                        CONF_DEVICE_SCAN_INTERVAL,
                        default=entry.options.get(
                            CONF_DEVICE_SCAN_INTERVAL,
                            entry.data.get(
                                CONF_DEVICE_SCAN_INTERVAL, DEFAULT_DEVICE_SCAN_INTERVAL
                            ),
                        ),
                    ): vol.All(cv.positive_int, vol.Range(min=10, max=3600)),
                }
            ),
        )
