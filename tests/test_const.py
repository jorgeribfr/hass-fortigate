"""Import tests to ensure constants module is covered."""

from custom_components.fortigate import const


def test_constants() -> None:
    assert const.DOMAIN == "fortigate"
    assert const.DEFAULT_HOST == ""
    assert const.CONF_DEVICE_TRACKING == "device_tracking"
    assert const.DEFAULT_DEVICE_TRACKING is True
    assert const.SIGNAL_DEVICE_NEW.format(entry_id="x").startswith("fortigate-device-new-")
    assert const.SIGNAL_DEVICES_CLEARED.format(entry_id="x").startswith(
        "fortigate-devices-cleared-"
    )
