"""Control AwoX/EGLO Bluetooth mesh lamps through adapters and Bluetooth proxies."""

from __future__ import annotations

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntry

from .const import DOMAIN, PLATFORMS
from .mesh import AwoxConfigEntry, AwoxMesh


async def async_setup_entry(hass: HomeAssistant, entry: AwoxConfigEntry) -> bool:
    """Set up a mesh."""
    mesh = AwoxMesh(hass, entry)
    await mesh.async_load()
    entry.runtime_data = mesh
    mesh.hub_device_id = (
        dr.async_get(hass)
        .async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, str(entry.unique_id))},
            name=f"AwoX Mesh {mesh.name}",
            manufacturer="AwoX",
            model="Bluetooth Mesh",
        )
        .id
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def stop(_: Event) -> None:
        await mesh.async_stop()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop))
    mesh.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AwoxConfigEntry) -> bool:
    """Unload a mesh."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: AwoxConfigEntry) -> None:
    """Remove the stored lamps."""
    await AwoxMesh(hass, entry).async_remove_store()


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: AwoxConfigEntry, device: DeviceEntry
) -> bool:
    """Allow to delete lamps that are not reachable."""
    mesh = entry.runtime_data
    for domain, identifier in device.identifiers:
        if domain != DOMAIN:
            continue
        for lamp in list(mesh.devices.values()):
            if identifier == f"{entry.unique_id}-{lamp.target_id}":
                if lamp.status.online and mesh.available:
                    return False
                mesh.async_forget(lamp.target_id)
                return True
        # Never remove the mesh itself, groups only when nothing uses them
        return identifier != entry.unique_id and not any(
            identifier == f"{entry.unique_id}-group-{group_id}"
            and mesh.members(group_id)
            for group_id in mesh.groups
        )
    return False
