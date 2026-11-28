"""An Identify button per BoxLo device: flashes its strip so you can find it."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import BoxLoError
from .coordinator import BoxLoCoordinator
from .entity import BoxLoEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    coordinator: BoxLoCoordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _add_new() -> None:
        new = [IdentifyButton(coordinator, d["id"]) for d in coordinator.data.get("devices", []) if d["id"] not in known]
        known.update(e.node_id for e in new)
        if new:
            add(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class IdentifyButton(BoxLoEntity, ButtonEntity):
    _attr_name = "Identify"
    _attr_icon = "mdi:led-strip-variant"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: BoxLoCoordinator, node_id: int) -> None:
        super().__init__(coordinator, node_id)
        self.node_id = node_id
        self._attr_unique_id = f"boxlo_identify_{node_id}"

    async def async_press(self) -> None:
        try:
            await self.coordinator.api.identify(self.node_id)
        except BoxLoError as err:
            raise HomeAssistantError(str(err)) from err
