"""Measurements of AwoX plugs."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfElectricPotential, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AwoxEntity, async_add_targets
from .mesh import AwoxConfigEntry, AwoxMesh, MeshDevice, MeshTarget
from .products import Kind

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AwoxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors, only some plugs can measure."""

    def create(target: MeshTarget) -> Iterable[AwoxSensor]:
        if (
            isinstance(target, MeshDevice)
            and target.product_code is not None
            and target.product.kind is Kind.PLUG
            and "PLUS" in target.product.name
        ):
            yield AwoxSensor(
                entry.runtime_data,
                target,
                "power",
                SensorDeviceClass.POWER,
                UnitOfPower.WATT,
            )
            yield AwoxSensor(
                entry.runtime_data,
                target,
                "voltage",
                SensorDeviceClass.VOLTAGE,
                UnitOfElectricPotential.VOLT,
            )

    async_add_targets(entry, async_add_entities, create)


class AwoxSensor(AwoxEntity, SensorEntity):
    """Power or voltage of a plug."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        mesh: AwoxMesh,
        target: MeshDevice,
        key: str,
        device_class: SensorDeviceClass,
        unit: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(mesh, target, key)
        self._key = key
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self) -> float | None:
        """Return the measured value."""
        return getattr(self.target, self._key)
