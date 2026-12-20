"""Base entity for AwoX lamps and groups."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .mesh import AwoxConfigEntry, AwoxMesh, MeshDevice, MeshGroup, MeshTarget


@callback
def async_add_targets(
    entry: AwoxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    create: Callable[[MeshTarget], Iterable[Entity]],
) -> None:
    """Add entities for all known targets and those found later."""
    mesh = entry.runtime_data

    @callback
    def add(target: MeshTarget) -> None:
        if entities := list(create(target)):
            async_add_entities(entities)

    for target in (*mesh.devices.values(), *mesh.groups.values()):
        add(target)
    mesh.new_target_listeners.add(add)
    entry.async_on_unload(lambda: mesh.new_target_listeners.discard(add))


@callback
def _zigbee_twin(hass: HomeAssistant, address: str) -> tuple[str | None, str | None]:
    """Return name and area if the same lamp is already known over Zigbee.

    The Zigbee address of the combined lamps starts with the Bluetooth address.
    """
    for device in dr.async_get(hass).devices:
        for kind, value in device.connections:
            if kind == "zigbee" and value.upper().startswith(address):
                area = (
                    ar.async_get(hass).async_get_area(device.area_id)
                    if device.area_id
                    else None
                )
                return device.name_by_user or device.name, area.name if area else None
    return None, None


class AwoxEntity(Entity):
    """Entity of a lamp, plug or group."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, mesh: AwoxMesh, target: MeshTarget, key: str = "") -> None:
        """Initialize the entity."""
        self.mesh = mesh
        self.target = target
        prefix = "group-" if isinstance(target, MeshGroup) else ""
        identifier = f"{mesh.entry.unique_id}-{prefix}{target.target_id}"
        self._attr_unique_id = f"{identifier}-{key}" if key else identifier
        info: dict[str, Any] = {"identifiers": {(DOMAIN, identifier)}}
        if mesh.hub_device_id:
            info["via_device_id"] = mesh.hub_device_id
        if isinstance(target, MeshDevice):
            product = target.product
            name = area = None
            if target.address:
                info["connections"] = {(CONNECTION_BLUETOOTH, target.address)}
                name, area = _zigbee_twin(mesh.hass, target.address)
            info["name"] = (
                f"{name} BLE" if name else f"{product.name} {target.target_id}"
            )
            info["manufacturer"] = product.manufacturer
            info["model"] = product.name
            info["model_id"] = product.model
            if area:
                info["suggested_area"] = area
        else:
            info["name"] = f"AwoX Zone {target.target_id}"
            info["manufacturer"] = "AwoX"
            info["model"] = "Zone"
        self._attr_device_info = DeviceInfo(**info)

    async def async_added_to_hass(self) -> None:
        """Listen for updates."""
        self.target.listeners.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.target.listeners.discard(self.async_write_ha_state)
        )

    @property
    def available(self) -> bool:
        """Return if the lamp can be reached."""
        return self.mesh.available and self.target.status.online
