"""BoxLo for Home Assistant: find anything in your boxes, and the right box lights up.

Made by MagicBoxes (https://boxlo.co.uk). Talks to the BoxLo live service with a
Home Assistant key made in My Boxes.
"""
from __future__ import annotations

import logging
import os
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import config_validation as cv, intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BoxLoApi, BoxLoAuthError, BoxLoError
from .const import CONF_KEY, DOMAIN
from .coordinator import BoxLoCoordinator

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.LIGHT, Platform.BUTTON, Platform.BINARY_SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type BoxLoConfigEntry = ConfigEntry[BoxLoCoordinator]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the actions and voice intents once."""
    _register_services(hass)
    intent.async_register(hass, FindIntent())
    intent.async_register(hass, AddItemIntent())
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BoxLoConfigEntry) -> bool:
    api = BoxLoApi(async_get_clientsession(hass), entry.data[CONF_KEY])
    coordinator = BoxLoCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.start_live()
    await _install_sentences(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BoxLoConfigEntry) -> bool:
    await entry.runtime_data.stop_live()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


# ---------------------------------------------------------------- helpers

def _coordinator(hass: HomeAssistant) -> BoxLoCoordinator:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise HomeAssistantError("BoxLo isn't connected yet. Add the BoxLo integration with a key from My Boxes.")


def _where(coord: BoxLoCoordinator, box: dict[str, Any]) -> tuple[str, str]:
    dev = coord.device(box.get("node")) or {}
    return dev.get("area") or "", dev.get("name") or ""


async def find_item(coord: BoxLoCoordinator, query: str) -> dict[str, Any]:
    """Search, light the best match's box, and say where it is."""
    query = (query or "").strip()
    if not query:
        raise HomeAssistantError("Say what you're looking for")
    try:
        items = await coord.api.search(query)
    except BoxLoAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except BoxLoError as err:
        raise HomeAssistantError(str(err)) from err
    if not items:
        return {"found": False, "query": query, "speech": f"I couldn't find {query} in your boxes."}
    it = items[0]
    box = it["box"]
    try:
        res = await coord.api.locate_box(box["id"])
    except BoxLoError as err:
        raise HomeAssistantError(str(err)) from err
    located = res.get("located") or {}
    coord.set_lit({"node": res.get("node"), "box": box["id"], "from": located.get("from"), "to": located.get("to"),
                   "hex": located.get("hex"), "flash": located.get("flash", 0)})
    area = box.get("area") or ""
    device = box.get("nodename") or ""
    place = f"box {box['no']}" + (f" in the {area}" if area else (f" on {device}" if device else ""))
    extra = f" There are {len(items) - 1} more matches in My Boxes." if len(items) > 1 else ""
    loan = f" It's on loan to {it['loan_to']}." if it.get("loan_to") else ""
    return {"found": True, "query": query, "item": it["name"], "quantity": it.get("qty"), "box": box["no"], "area": area,
            "device": box.get("nodename") or "", "speech": f"Found your {it['name']} in {place}. I've lit it up.{loan}{extra}"}


async def add_item(coord: BoxLoCoordinator, name: str, box_no: int, qty: int = 1) -> dict[str, Any]:
    name = (name or "").strip()
    box = next((b for b in (coord.data or {}).get("boxes", []) if int(b["no"]) == int(box_no)), None)
    if not name:
        raise HomeAssistantError("Say what to add")
    if not box:
        return {"added": False, "speech": f"You don't have a box {box_no}."}
    try:
        await coord.api.add_item(box["id"], name, max(1, int(qty or 1)))
    except BoxLoError as err:
        raise HomeAssistantError(str(err)) from err
    await coord.async_request_refresh()
    return {"added": True, "item": name, "box": box_no, "speech": f"Added {name} to box {box_no}."}


# ---------------------------------------------------------------- actions

FIND_SCHEMA = vol.Schema({vol.Required("item"): cv.string})
ADD_SCHEMA = vol.Schema({vol.Required("item"): cv.string, vol.Required("box"): vol.Coerce(int), vol.Optional("quantity", default=1): vol.Coerce(int)})


def _register_services(hass: HomeAssistant) -> None:
    async def _find(call: ServiceCall) -> ServiceResponse:
        return await find_item(_coordinator(hass), call.data["item"])

    async def _clear(call: ServiceCall) -> None:
        coord = _coordinator(hass)
        try:
            await coord.api.clear()
        except BoxLoError as err:
            raise HomeAssistantError(str(err)) from err
        coord.set_lit(None)

    async def _add(call: ServiceCall) -> ServiceResponse:
        return await add_item(_coordinator(hass), call.data["item"], call.data["box"], call.data.get("quantity", 1))

    hass.services.async_register(DOMAIN, "find", _find, schema=FIND_SCHEMA, supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "clear", _clear)
    hass.services.async_register(DOMAIN, "add_item", _add, schema=ADD_SCHEMA, supports_response=SupportsResponse.OPTIONAL)


# ---------------------------------------------------------------- Assist

class FindIntent(intent.IntentHandler):
    """'Where is my drill?'"""

    intent_type = "BoxLoFind"
    description = "Finds an item in BoxLo and lights the box it is in"
    slot_schema = {vol.Required("boxlo_item"): cv.string}

    async def async_handle(self, intent_obj: intent.Intent) -> intent.IntentResponse:
        slots = self.async_validate_slots(intent_obj.slots)
        result = await find_item(_coordinator(intent_obj.hass), slots["boxlo_item"]["value"])
        response = intent_obj.create_response()
        response.async_set_speech(result["speech"])
        return response


class AddItemIntent(intent.IntentHandler):
    """'Add spare fuses to box four.'"""

    intent_type = "BoxLoAddItem"
    description = "Adds an item to a BoxLo box"
    slot_schema = {vol.Required("boxlo_item"): cv.string, vol.Required("boxlo_box"): vol.Coerce(int)}

    async def async_handle(self, intent_obj: intent.Intent) -> intent.IntentResponse:
        slots = self.async_validate_slots(intent_obj.slots)
        result = await add_item(_coordinator(intent_obj.hass), slots["boxlo_item"]["value"], slots["boxlo_box"]["value"])
        response = intent_obj.create_response()
        response.async_set_speech(result["speech"])
        return response


async def _install_sentences(hass: HomeAssistant) -> None:
    """Put BoxLo's Assist sentences in custom_sentences/en, then reload Assist so they work straight away."""
    src = os.path.join(os.path.dirname(__file__), "sentences_en.yaml")
    dst = hass.config.path("custom_sentences", "en", "boxlo.yaml")

    def _copy() -> bool:
        new = open(src, encoding="utf-8").read()
        if os.path.exists(dst) and open(dst, encoding="utf-8").read() == new:
            return False
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(new)
        return True

    try:
        if await hass.async_add_executor_job(_copy) and hass.services.has_service("conversation", "reload"):
            await hass.services.async_call("conversation", "reload", {}, blocking=False)
    except OSError as err:
        _LOGGER.warning("Could not install BoxLo voice sentences: %s", err)
