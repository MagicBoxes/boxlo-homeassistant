"""Set-up screen: paste the key made in My Boxes."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BoxLoApi, BoxLoAuthError, BoxLoError
from .const import CONF_KEY, DOMAIN, KEY_PREFIX

SCHEMA = vol.Schema({vol.Required(CONF_KEY): str})


class BoxLoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for a BoxLo Home Assistant key and check it."""

    VERSION = 1

    async def _check(self, key: str) -> tuple[dict[str, Any] | None, dict[str, str]]:
        key = key.strip()
        if not key.startswith(KEY_PREFIX):
            return None, {CONF_KEY: "not_a_key"}
        try:
            snap = await BoxLoApi(async_get_clientsession(self.hass), key).snapshot()
        except BoxLoAuthError:
            return None, {CONF_KEY: "invalid_key"}
        except BoxLoError:
            return None, {"base": "cannot_connect"}
        return snap, {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            snap, errors = await self._check(user_input[CONF_KEY])
            if snap:
                await self.async_set_unique_id(f"account_{snap['account']['id']}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"BoxLo ({snap['account'].get('name') or 'my boxes'})",
                    data={CONF_KEY: user_input[CONF_KEY].strip()},
                )
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            snap, errors = await self._check(user_input[CONF_KEY])
            if snap:
                entry = self._get_reauth_entry()
                if entry.unique_id != f"account_{snap['account']['id']}":
                    return self.async_abort(reason="wrong_account")
                return self.async_update_reload_and_abort(entry, data={CONF_KEY: user_input[CONF_KEY].strip()})
        return self.async_show_form(step_id="reauth_confirm", data_schema=SCHEMA, errors=errors)
