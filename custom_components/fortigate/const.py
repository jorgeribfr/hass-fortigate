"""Constants for the FortiGate integration."""

DOMAIN = "fortigate"

# FortiOS icon on the HA brands CDN (entity pictures). Integration UI icons live in brand/.
BRAND_ICON_URL = "https://brands.home-assistant.io/fortios/icon.png"

CONF_VDOM = "vdom"
CONF_INTERFACES = "interfaces"
CONF_STATS_INTERVAL = "stats_interval"
CONF_DEVICE_SCAN_INTERVAL = "device_scan_interval"
CONF_DEVICE_TRACKING = "device_tracking"

DEVICE_RDNS_HOSTNAME = "rdns_hostname"
DEVICE_MAC_VENDOR = "mac_vendor"
RDNS_LOOKUP_CONCURRENCY = 10

DEFAULT_HOST = ""
DEFAULT_PORT = 443
UNROUTABLE_IPV4 = "0.0.0.0"
DEFAULT_VDOM = "root"
DEFAULT_VERIFY_SSL = False
DEFAULT_STATS_INTERVAL = 60
DEFAULT_DEVICE_SCAN_INTERVAL = 30
DEFAULT_DEVICE_TRACKING = True
REST_TIMEOUT = 15
MINIMUM_SUPPORTED_VERSION = "6.4.3"

API_MONITOR_SYSTEM_STATUS = "monitor/system/status"
API_MONITOR_RESOURCE_USAGE = "monitor/system/resource/usage"
API_MONITOR_INTERFACES = "monitor/system/interface"
API_MONITOR_DEVICES = "monitor/user/device/query"
API_MONITOR_HA_PEER = "monitor/system/ha-peer"
API_MONITOR_SDWAN_HEALTH = "monitor/virtual-wan/health-check"
API_MONITOR_FORTIVIEW_REALTIME = "monitor/fortiview/realtime-statistics"
API_CMDB_VDOM_LIST = "cmdb/system/vdom"

SIGNAL_DEVICE_NEW = "fortigate-device-new-{entry_id}"
SIGNAL_DEVICE_UPDATE = "fortigate-device-update-{entry_id}"
SIGNAL_DEVICES_CLEARED = "fortigate-devices-cleared-{entry_id}"
