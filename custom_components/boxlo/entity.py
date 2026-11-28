"""Shared device details for BoxLo entities."""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DASHBOARD_URL, DOMAIN, MANUFACTURER, MODEL
from .coordinator import BoxLoCoordinator


def device_info(dev: dict[str, Any]) -> DeviceInfo:
    """One Home Assistant device per BoxLo device, placed in its area."""
    return DeviceInfo(
        identifiers={(DOMAIN, str(dev["mac"] or dev["id"]))},
        name=dev["name"],
        manufacturer=MANUFACTURER,
        model=MODEL,
        sw_version=dev.get("fw") or None,
        suggested_area=dev.get("area") or None,
        configuration_url=DASHBOARD_URL,
    )


class BoxLoEntity(CoordinatorEntity[BoxLoCoordinator]):
    """Base for entities that belong to one BoxLo device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BoxLoCoordinator, node_id: int) -> None:
        super().__init__(coordinator)
        self._node_id = node_id
        dev = coordinator.device(node_id) or {"id": node_id, "mac": str(node_id), "name": f"BoxLo {node_id}"}
        self._attr_device_info = device_info(dev)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.device(self._node_id) is not None
