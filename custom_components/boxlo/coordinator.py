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
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BoxLoApi, BoxLoAuthError, BoxLoError
from .const import DOMAIN, SCAN_SECONDS, WS_URL
from . import local

_LOGGER = logging.getLogger(__name__)


class BoxLoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Snapshot of devices, boxes, items and what is lit, kept current by the live feed."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: BoxLoApi) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=SCAN_SECONDS), config_entry=entry)
        self.api = api
        self._ws_task: asyncio.Task | None = None
        self._stopping = False
        # The last snapshot is kept on disk, so local control works even after a restart with the internet down.
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.cloud_ok = True

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self.api.snapshot()
        except BoxLoAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except BoxLoError as err:
            self.cloud_ok = False
            cached = self.data or await self._store.async_load()
            if cached and any(local.can_local(d) for d in cached.get("devices", [])):
                _LOGGER.info("BoxLo can't be reached (%s); using local control for devices on this network", err)
                return cached
            raise UpdateFailed(str(err)) from err
        self.cloud_ok = True
        await self._store.async_save(data)
        return data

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

    # ---------- commands: BoxLo first, the local network if BoxLo can't be reached ----------

    def _look(self) -> tuple[str, int]:
        look = (self.data or {}).get("look", {})
        return (look.get("hex") or "39d17f"), (1 if look.get("style") == "flash" else 0)

    async def light_box(self, box_id: int, hex_colour: str | None = None, flash: int | None = None) -> dict[str, Any]:
        """Light one box. Returns the lit state."""
        try:
            res = await self.api.locate_box(box_id, hex_colour, flash)
            located = res.get("located") or {}
            lit = {"node": res.get("node"), "box": box_id, "from": located.get("from"), "to": located.get("to"),
                   "hex": located.get("hex"), "flash": located.get("flash", 0)}
        except BoxLoAuthError:
            raise
        except BoxLoError as err:
            box = self.box(box_id)
            dev = self.device(box["node"]) if box else None
            if not box or not local.can_local(dev):
                raise HomeAssistantError(f"{err}. Local control needs firmware 8.1.0 on that device.") from err
            look_hex, look_flash = self._look()
            hx = hex_colour or look_hex
            fl = look_flash if flash is None else flash
            await local.send(dev, "light", box["from"], box["to"], hx, fl)
            lit = {"node": box["node"], "box": box_id, "from": box["from"], "to": box["to"], "hex": hx, "flash": fl, "local": 1}
        self.set_lit(lit)
        return lit

    async def clear_all(self) -> None:
        try:
            await self.api.clear()
        except BoxLoAuthError:
            raise
        except BoxLoError as err:
            devs = [d for d in (self.data or {}).get("devices", []) if local.can_local(d)]
            if not devs:
                raise HomeAssistantError(str(err)) from err
            for d in devs:
                await local.send(d, "clear")
        self.set_lit(None)

    async def identify(self, node_id: int) -> None:
        try:
            await self.api.identify(node_id)
        except BoxLoAuthError:
            raise
        except BoxLoError as err:
            dev = self.device(node_id)
            if not local.can_local(dev):
                raise HomeAssistantError(str(err)) from err
            await local.send(dev, "identify")

    def search_cached(self, query: str) -> list[dict[str, Any]]:
        """Search the saved snapshot when BoxLo can't be reached. Same shape as the service's search."""
        q = query.lower().strip()
        data = self.data or {}
        boxes = {b["id"]: b for b in data.get("boxes", [])}
        hits = [i for i in data.get("items", []) if q in str(i.get("name", "")).lower() and i.get("box") in boxes]
        hits.sort(key=lambda i: (str(i["name"]).lower() != q, len(str(i["name"]))))
        out = []
        for i in hits:
            b = boxes[i["box"]]
            dev = self.device(b["node"]) or {}
            out.append({"name": i["name"], "qty": i.get("qty"), "box": {"id": b["id"], "no": b["no"], "area": dev.get("area") or "",
                                                                        "nodename": dev.get("name") or ""}})
        return out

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
