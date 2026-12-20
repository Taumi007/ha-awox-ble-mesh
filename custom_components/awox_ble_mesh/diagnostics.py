"""Diagnostics of an AwoX mesh."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .discovery import async_entry_lamps
from .mesh import AwoxConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AwoxConfigEntry
) -> dict[str, Any]:
    """Return diagnostics, without the credentials."""
    mesh = entry.runtime_data
    connection = mesh.connection
    return {
        "entry_lamp": connection.address if connection else None,
        "adapter": connection.scanner_name if connection else None,
        "connections": {
            address: c.scanner_name for address, c in mesh.connections.items()
        },
        "connectable_lamps": async_entry_lamps(hass, mesh.name),
        "devices": [
            {
                "mesh_id": device.target_id,
                "product_code": device.product_code,
                "address": device.address,
                "groups": sorted(device.groups),
                "status": asdict(device.status),
                "offline_reports": device.flaps,
            }
            for device in mesh.devices.values()
        ],
    }
