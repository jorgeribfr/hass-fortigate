"""Application credentials for FortiGate.

Registers the integration with the Home Assistant application credentials
store so users can manage FortiGate REST API tokens centrally from
Settings → Devices & Services → Application Credentials.
"""

from homeassistant.core import HomeAssistant


async def async_get_description_placeholders(
    hass: HomeAssistant,
) -> dict[str, str]:
    """Return description placeholders for the credential form."""
    return {
        "more_info_url": "https://github.com/jorgeribfr/hass-fortigate",
    }
