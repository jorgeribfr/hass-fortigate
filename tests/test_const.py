"""Import tests to ensure constants module is covered."""

from custom_components.fortigate import const


def test_constants() -> None:
    assert const.DOMAIN == "fortigate"
    assert const.DEFAULT_HOST
    assert const.SIGNAL_DEVICE_NEW.format(entry_id="x").startswith("fortigate-device-new-")
