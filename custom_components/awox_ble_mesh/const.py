"""Constants for the AwoX BLE Mesh integration."""

from homeassistant.const import Platform

DOMAIN = "awox_ble_mesh"

CONF_MESH_NAME = "mesh_name"
CONF_MESH_PASSWORD = "mesh_password"
CONF_MESH_KEY = "mesh_key"

# Name and password of lamps that belong to no mesh
UNPAIRED_NAME = "unpaired"
UNPAIRED_PASSWORD = "1234"

# Bluetooth company id used by AwoX/EGLO mesh lamps
MANUFACTURER_ID = 0x0160
GROUP_OFFSET = 0x8000

PLATFORMS = [Platform.BINARY_SENSOR, Platform.LIGHT, Platform.SENSOR, Platform.SWITCH]
