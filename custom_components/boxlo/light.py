"""Every BoxLo box as a light: on lights that box on the shelf, off clears it."""
from __future__ import annotations

from typing import Any

from homeassistant.components.light import ATTR_EFFECT, ATTR_RGB_COLOR, ColorMode, LightEntity, LightEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import BoxLoError
from .const import EFFECT_FLASH, EFFECT_STEADY
from .coordinator import BoxLoCoordinator
from .entity import BoxLoEntity


def _rgb(hex_colour: str | None) -> tuple[int, int, int]:
    h = (hex_colour or "39d17f").lstrip("#")
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 57, 209, 127


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    coordinator: BoxLoCoordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _add_new() -> None:
        new = [BoxLight(coordinator, b) for b in coordinator.data.get("boxes", []) if b["id"] not in known]
        known.update(e.box_id for e in new)
        if new:
            add(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class BoxLight(BoxLoEntity, LightEntity):
    """One box on a BoxLo shelf."""

    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_supported_features = LightEntityFeature.EFFECT
    _attr_effect_list = [EFFECT_STEADY, EFFECT_FLASH]

    def __init__(self, coordinator: BoxLoCoordinator, box: dict[str, Any]) -> None:
        super().__init__(coordinator, box["node"])
        self.box_id = box["id"]
        self._attr_unique_id = f"boxlo_box_{box['id']}"
        self._attr_translation_key = None
        self._attr_name = f"Box {box['no']}" + (f" {box['label']}" if box.get("label") else "")

    @property
    def _box(self) -> dict[str, Any] | None:
        return self.coordinator.box(self.box_id)

    @property
    def available(self) -> bool:
        return super().available and self._box is not None

    @property
    def is_on(self) -> bool:
        lit = self.coordinator.lit
        return bool(lit and lit.get("box") == self.box_id)

    @property
    def rgb_color(self) -> tuple[int, int, int]:
        lit = self.coordinator.lit
        if self.is_on and lit:
            return _rgb(lit.get("hex"))
        return _rgb((self.coordinator.data or {}).get("look", {}).get("hex"))

    @property
    def effect(self) -> str:
        lit = self.coordinator.lit
        if self.is_on and lit:
            return EFFECT_FLASH if lit.get("flash") else EFFECT_STEADY
        return EFFECT_FLASH if (self.coordinator.data or {}).get("look", {}).get("style") == "flash" else EFFECT_STEADY

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        b = self._box or {}
        dev = self.coordinator.device(self._node_id) or {}
        return {"box_number": b.get("no"), "items": b.get("items"), "device": dev.get("name"), "area": dev.get("area"),
                "leds": f"{b.get('from')}-{b.get('to')}" if b else None}

    async def async_turn_on(self, **kwargs: Any) -> None:
        hex_colour = None
        if ATTR_RGB_COLOR in kwargs:
            r, g, b = kwargs[ATTR_RGB_COLOR]
            hex_colour = f"{r:02x}{g:02x}{b:02x}"
        flash = None
        if ATTR_EFFECT in kwargs:
            flash = 1 if kwargs[ATTR_EFFECT] == EFFECT_FLASH else 0
        try:
            res = await self.coordinator.api.locate_box(self.box_id, hex_colour, flash)
        except BoxLoError as err:
            raise HomeAssistantError(str(err)) from err
        located = res.get("located") or {}
        self.coordinator.set_lit({"node": res.get("node"), "box": self.box_id, "from": located.get("from"), "to": located.get("to"),
                                  "hex": located.get("hex"), "flash": located.get("flash", 0)})

    async def async_turn_off(self, **kwargs: Any) -> None:
        if not self.is_on:
            return
        try:
            await self.coordinator.api.clear()
        except BoxLoError as err:
            raise HomeAssistantError(str(err)) from err
        self.coordinator.set_lit(None)
