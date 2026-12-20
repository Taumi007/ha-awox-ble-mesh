"""Connection state of an AwoX mesh."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .mesh import AwoxConfigEntry, AwoxMesh

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AwoxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the connection sensor."""
    async_add_entities([AwoxConnectionSensor(entry.runtime_data)])


class AwoxConnectionSensor(BinarySensorEntity):
    """Shows if and through which lamp the mesh is connected."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, mesh: AwoxMesh) -> None:
        """Initialize the sensor."""
        self.mesh = mesh
        self._attr_unique_id = f"{mesh.entry.unique_id}-connection"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(mesh.entry.unique_id))}
        )

    async def async_added_to_hass(self) -> None:
        """Listen for updates."""
        self.mesh.connection_listeners.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.mesh.connection_listeners.discard(self.async_write_ha_state)
        )

    @property
    def is_on(self) -> bool:
        """Return if the mesh is connected."""
        return self.mesh.connection is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the lamp and the adapter or proxy in use."""
        connection = self.mesh.connection
        connections = self.mesh.connections.values()
        return {
            "entry_lamp": connection.address if connection else None,
            "adapter": connection.scanner_name if connection else None,
            "entry_lamps": [c.address for c in connections],
            "adapters": [c.scanner_name for c in connections],
        }
