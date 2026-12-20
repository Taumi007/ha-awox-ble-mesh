"""Plugs of an AwoX mesh."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AwoxEntity, async_add_targets
from .mesh import AwoxConfigEntry, MeshDevice, MeshTarget
from .products import Kind
from .protocol import Power

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AwoxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the plugs."""

    def create(target: MeshTarget) -> Iterable[AwoxSwitch]:
        if (
            isinstance(target, MeshDevice)
            and target.product_code is not None
            and target.product.kind is Kind.PLUG
        ):
            yield AwoxSwitch(entry.runtime_data, target)

    async_add_targets(entry, async_add_entities, create)


class AwoxSwitch(AwoxEntity, SwitchEntity):
    """A plug."""

    _attr_name = None
    _attr_device_class = SwitchDeviceClass.OUTLET

    @property
    def is_on(self) -> bool:
        """Return if the plug is on."""
        return self.target.status.on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the plug on."""
        await self.mesh.async_send(self.target, [Power(True)], on=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the plug off."""
        await self.mesh.async_send(self.target, [Power(False)], on=False)
