"""Find lamps in the data of the Bluetooth integration."""

from __future__ import annotations

from habluetooth import HaScanner

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_ble_device_from_address,
    async_discovered_service_info,
    async_scanner_devices_by_address,
)
from homeassistant.core import HomeAssistant, callback

from .const import MANUFACTURER_ID, UNPAIRED_NAME


def _lamp_data(info: BluetoothServiceInfoBleak) -> bytes | None:
    """Return the AwoX advertisement data, which repeats the end of the address."""
    data = info.manufacturer_data.get(MANUFACTURER_ID)
    if data is None or len(data) < 6:
        return None
    return data if data[2:6][::-1].hex(":").upper() == info.address[6:] else None


@callback
def async_mesh_names(hass: HomeAssistant) -> list[str]:
    """Return the names of all meshes in range."""
    return sorted(
        {
            info.name
            for info in async_discovered_service_info(hass, False)
            if _lamp_data(info)
            and info.name
            and info.name not in (info.address, UNPAIRED_NAME)
        }
    )


@callback
def async_entry_lamps(hass: HomeAssistant, mesh_name: str) -> list[str]:
    """Return the addresses we can connect to, best first.

    Lamps reached best through a proxy come first: BlueZ on a local adapter does not
    get along with the way the lamps enable their status reports.
    """
    lamps: list[tuple[bool, int, str]] = []
    for info in async_discovered_service_info(hass, True):
        if info.name != mesh_name or not _lamp_data(info):
            continue
        paths = sorted(
            async_scanner_devices_by_address(hass, info.address, True),
            key=lambda path: path.advertisement.rssi,
            reverse=True,
        )
        if paths:
            lamps.append(
                (
                    isinstance(paths[0].scanner, HaScanner),
                    -paths[0].advertisement.rssi,
                    info.address,
                )
            )
    return [address for _, _, address in sorted(lamps)]


@callback
def async_is_unpaired(hass: HomeAssistant, address: str | None) -> bool:
    """Return if the lamp was last seen without a mesh."""
    return any(
        info.address == address and info.name == UNPAIRED_NAME
        for info in async_discovered_service_info(hass, False)
    )


@callback
def async_connectable(hass: HomeAssistant, address: str | None) -> bool:
    """Return if an adapter or proxy can connect to the lamp."""
    return bool(address and async_ble_device_from_address(hass, address, True))


@callback
def async_identify(hass: HomeAssistant, mac_suffix: str) -> tuple[str, int] | None:
    """Return address and 16 bit product code of the lamp with this address ending."""
    for info in async_discovered_service_info(hass, False):
        if info.address[6:] == mac_suffix and (data := _lamp_data(info)):
            return info.address, int.from_bytes(data[:2], "little")
    return None
