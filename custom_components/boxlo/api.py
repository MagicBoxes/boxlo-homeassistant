"""Small client for the BoxLo service (api.boxlo.co.uk)."""
from __future__ import annotations

from typing import Any

import aiohttp

from .const import API_BASE


class BoxLoError(Exception):
    """The service refused or could not be reached."""


class BoxLoAuthError(BoxLoError):
    """The key was not recognised or has been removed."""


class BoxLoApi:
    """Calls BoxLo with a Home Assistant key."""

    def __init__(self, session: aiohttp.ClientSession, key: str, base: str = API_BASE) -> None:
        self._session = session
        self._key = key
        self._base = base.rstrip("/")

    @property
    def key(self) -> str:
        return self._key

    async def _call(self, method: str, path: str, body: dict | None = None, params: dict | None = None) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self._key}", "X-BoxLo-Client": "home-assistant"}
        try:
            async with self._session.request(
                method, self._base + path, json=body, params=params, headers=headers,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                try:
                    data = await resp.json(content_type=None)
                except ValueError:
                    data = {}
                if resp.status == 401:
                    raise BoxLoAuthError(data.get("error") or "Key not recognised")
                if resp.status >= 400 or not data.get("ok"):
                    raise BoxLoError(data.get("error") or f"BoxLo answered {resp.status}")
                return data
        except (aiohttp.ClientError, TimeoutError) as err:
            raise BoxLoError(f"Could not reach BoxLo: {err}") from err

    async def snapshot(self) -> dict[str, Any]:
        return await self._call("GET", "/v1/ha/snapshot")

    async def search(self, query: str) -> list[dict[str, Any]]:
        return (await self._call("GET", "/v1/search", params={"q": query})).get("items", [])

    async def locate_box(self, box_id: int, hex_colour: str | None = None, flash: int | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"box": box_id}
        if hex_colour:
            body["hex"] = hex_colour
        if flash is not None:
            body["flash"] = flash
        return await self._call("POST", "/v1/locate", body)

    async def clear(self) -> None:
        await self._call("POST", "/v1/clear", {})

    async def add_item(self, box_id: int, name: str, qty: int = 1) -> dict[str, Any]:
        return await self._call("POST", "/v1/items", {"box": box_id, "name": name, "qty": qty})

    async def identify(self, node_id: int) -> None:
        await self._call("POST", f"/v1/devices/{node_id}/identify", {})
