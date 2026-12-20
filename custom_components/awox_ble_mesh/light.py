"""Lights of an AwoX mesh."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    EFFECT_OFF,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AwoxEntity, async_add_targets
from .mesh import AwoxConfigEntry, AwoxMesh, MeshDevice, MeshGroup, MeshTarget
from .products import Kind
from .protocol import (
    EFFECT_CANDLE,
    EFFECT_PRESETS,
    MAX_TEMPERATURE,
    Action,
    Brightness,
    Color,
    Effect,
    Power,
    Temperature,
    from_temperature,
)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AwoxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the lights."""

    def create(target: MeshTarget) -> Iterable[AwoxLight]:
        if isinstance(target, MeshGroup):
            yield AwoxLight(entry.runtime_data, target, target.kind)
        elif isinstance(target, MeshDevice) and target.product_code is not None:
            if target.product.kind is not Kind.PLUG:
                yield AwoxLight(entry.runtime_data, target, target.product.kind)

    async_add_targets(entry, async_add_entities, create)


class AwoxLight(AwoxEntity, LightEntity):
    """A lamp or a group of lamps."""

    _attr_name = None
    _attr_translation_key = "lamp"
    _attr_min_color_temp_kelvin = from_temperature(MAX_TEMPERATURE)
    _attr_max_color_temp_kelvin = from_temperature(0)

    def __init__(self, mesh: AwoxMesh, target: MeshTarget, kind: Kind) -> None:
        """Initialize the light."""
        super().__init__(mesh, target)
        self._last_preset = "color_loop"
        if kind is Kind.RGB:
            self._attr_supported_color_modes = {ColorMode.RGB, ColorMode.COLOR_TEMP}
            self._attr_supported_features = LightEntityFeature.EFFECT
            self._attr_effect_list = [EFFECT_OFF, EFFECT_CANDLE, *EFFECT_PRESETS]
        elif kind is Kind.WHITE_TEMP:
            self._attr_supported_color_modes = {ColorMode.COLOR_TEMP}
        else:
            self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    @property
    def is_on(self) -> bool:
        """Return if the light is on."""
        return self.target.status.on

    @property
    def color_mode(self) -> ColorMode:
        """Return the active color mode."""
        modes = self._attr_supported_color_modes or set()
        if ColorMode.RGB in modes and self.target.status.color_mode:
            return ColorMode.RGB
        if ColorMode.COLOR_TEMP in modes:
            return ColorMode.COLOR_TEMP
        return ColorMode.BRIGHTNESS

    @property
    def brightness(self) -> int:
        """Return the brightness."""
        return self.target.status.brightness

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Return the color."""
        return self.target.status.rgb if self.color_mode is ColorMode.RGB else None

    @property
    def color_temp_kelvin(self) -> int | None:
        """Return the color temperature."""
        if self.color_mode is ColorMode.COLOR_TEMP:
            return self.target.status.kelvin
        return None

    @property
    def effect(self) -> str | None:
        """Return the running effect."""
        if not self._attr_effect_list:
            return None
        if self.target.status.candle:
            return EFFECT_CANDLE
        return self._last_preset if self.target.status.sequence else EFFECT_OFF

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on."""
        status = self.target.status
        # Colors are ignored by some lamps while they are off
        actions: list[Action] = [] if status.on else [Power(True)]
        changes: dict[str, Any] = {}
        color_mode = self.color_mode is ColorMode.RGB
        effect = kwargs.get(ATTR_EFFECT)
        rgb = kwargs.get(ATTR_RGB_COLOR)
        kelvin = kwargs.get(ATTR_COLOR_TEMP_KELVIN)

        if effect == EFFECT_OFF and rgb is None and kelvin is None:
            # Only a new color or temperature ends a program
            if color_mode and any(status.rgb):
                rgb = status.rgb
            else:
                kelvin = status.kelvin

        if rgb is not None:
            actions.append(Color(tuple(rgb)))
            changes |= {"rgb": tuple(rgb), "sequence": False, "candle": False}
            color_mode = True
        elif kelvin is not None:
            actions.append(Temperature(kelvin))
            changes |= {"kelvin": kelvin, "sequence": False, "candle": False}
            color_mode = False
        elif effect == EFFECT_CANDLE:
            actions.append(Effect(effect))
            changes |= {"sequence": False, "candle": True}
        elif effect in EFFECT_PRESETS:
            actions.append(Effect(effect))
            changes |= {"sequence": True, "candle": False}
            self._last_preset = effect

        if (brightness := kwargs.get(ATTR_BRIGHTNESS)) is not None:
            actions.append(Brightness(brightness, color_mode))
            changes["brightness"] = brightness

        await self.mesh.async_send(
            self.target,
            actions or [Power(True)],
            on=True,
            color_mode=color_mode,
            **changes,
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off."""
        await self.mesh.async_send(self.target, [Power(False)], on=False)
