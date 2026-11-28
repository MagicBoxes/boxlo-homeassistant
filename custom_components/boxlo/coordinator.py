"""Keeps the latest BoxLo snapshot and listens to the live feed."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BoxLoApi, BoxLoAuthError, BoxLoError
from .const import DOMAIN, SCAN_SECONDS, WS_URL

_LOGGER = logging.getLogger(__name__)


class BoxLoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Snapshot of devices, boxes, items and what is lit, kept current by the live feed."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: BoxLoApi) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=SCAN_SECONDS), config_entry=entry)
        self.api = api
        self._ws_task: asyncio.Task | None = None
        self._stopping = False

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.api.snapshot()
        except BoxLoAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except BoxLoError as err:
            raise UpdateFailed(str(err)) from err

    # ---------- helpers for entities and services ----------

    def device(self, node_id: int) -> dict[str, Any] | None:
        return next((d for d in (self.data or {}).get("devices", []) if d["id"] == node_id), None)

    def box(self, box_id: int) -> dict[str, Any] | None:
        return next((b for b in (self.data or {}).get("boxes", []) if b["id"] == box_id), None)

    @property
    def lit(self) -> dict[str, Any] | None:
        return (self.data or {}).get("lit")

    def set_lit(self, lit: dict[str, Any] | None) -> None:
        if self.data is None:
            return
        self.async_set_updated_data({**self.data, "lit": lit})

    # ---------- live feed ----------

    def start_live(self) -> None:
        if self._ws_task is None:
            self._ws_task = self.config_entry.async_create_background_task(self.hass, self._live_loop(), "boxlo live feed")

    async def stop_live(self) -> None:
        self._stopping = True
        if self._ws_task:
            self._ws_task.cancel()
            self._ws_task = None

    async def _live_loop(self) -> None:
        session = async_get_clientsession(self.hass)
        delay = 2
        while not self._stopping:
            try:
                async with session.ws_connect(
                    WS_URL, headers={"Authorization": f"Bearer {self.api.key}"}, heartbeat=30,
                ) as ws:
                    delay = 2
                    async for msg in ws:
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            continue
                        try:
                            data = json.loads(msg.data)
                        except ValueError:
                            continue
                        kind = data.get("t")
                        if kind in ("hello", "lit"):
                            self.set_lit(data.get("lit"))
                        elif kind == "changed":
                            await self.async_request_refresh()
                    if ws.close_code == 4001:
                        _LOGGER.warning("BoxLo removed this Home Assistant key; reconnect it in the integration settings")
                        self.config_entry.async_start_reauth(self.hass)
                        return
            except asyncio.CancelledError:
                return
            except Exception as err:  # noqa: BLE001 - keep the feed alive whatever happens
                _LOGGER.debug("BoxLo live feed dropped: %s", err)
            if self._stopping:
                return
            await asyncio.sleep(delay)
            delay = min(delay * 2, 120)
            # Catch up on anything missed while the feed was down.
            await self.async_request_refresh()
