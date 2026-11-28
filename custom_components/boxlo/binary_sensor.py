"""Online sensor per BoxLo device."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import BoxLoCoordinator
from .entity import BoxLoEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    coordinator: BoxLoCoordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _add_new() -> None:
        new = [OnlineSensor(coordinator, d["id"]) for d in coordinator.data.get("devices", []) if d["id"] not in known]
        known.update(e.node_id for e in new)
        if new:
            add(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class OnlineSensor(BoxLoEntity, BinarySensorEntity):
    _attr_name = "Online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: BoxLoCoordinator, node_id: int) -> None:
        super().__init__(coordinator, node_id)
        self.node_id = node_id
        self._attr_unique_id = f"boxlo_online_{node_id}"

    @property
    def is_on(self) -> bool:
        d = self.coordinator.device(self.node_id)
        return bool(d and d.get("online"))

    @property
    def extra_state_attributes(self):
        d = self.coordinator.device(self.node_id) or {}
        return {"firmware": d.get("fw"), "paused_by_plan": bool(d.get("paused"))}
