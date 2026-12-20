"""Config flow for the AwoX BLE Mesh integration."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .cloud import (
    CloudError,
    CloudLoginError,
    MeshCredentials,
    async_fetch_credentials,
)
from .connection import LampConnection
from .const import (
    CONF_MESH_KEY,
    CONF_MESH_NAME,
    CONF_MESH_PASSWORD,
    DOMAIN,
    UNPAIRED_NAME,
    UNPAIRED_PASSWORD,
)
from .discovery import async_entry_lamps, async_identify, async_mesh_names
from .mesh import CONNECTION_ERRORS
from .products import get_product
from .protocol import AuthenticationError

_LOGGER = logging.getLogger(__name__)

MAX_LENGTH = 16
MAX_ATTEMPTS = 3
SEARCH_ATTEMPTS = 15
SEARCH_DELAY = 2
PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class AwoxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the credentials of the mesh."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> AwoxOptionsFlow:
        """Return the flow that adds lamps."""
        return AwoxOptionsFlow()

    async def _async_validate(self, name: str, password: str) -> str | None:
        """Log in to a lamp nearby and return an error if that fails."""
        if max(len(name.encode()), len(password.encode())) > MAX_LENGTH:
            return "too_long"
        lamps = async_entry_lamps(self.hass, name)
        if not lamps:
            return "no_lamps"
        error = "cannot_connect"
        for address in lamps[:MAX_ATTEMPTS]:
            connection = LampConnection(self.hass, address, name, password)
            try:
                await connection.connect()
            except AuthenticationError:
                error = "invalid_auth"
            except CONNECTION_ERRORS as err:
                _LOGGER.debug("Connection to %s: %s", address, err or type(err))
            except Exception:
                _LOGGER.exception("Unexpected error with lamp %s", address)
                return "unknown"
            else:
                return None
            finally:
                await connection.disconnect()
        return error

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose where the credentials come from."""
        return self.async_show_menu(step_id="user", menu_options=["cloud", "manual"])

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the credentials, for example to add the mesh key."""
        return self.async_show_menu(
            step_id="reconfigure", menu_options=["cloud", "manual"]
        )

    async def _async_finish(self, mesh: MeshCredentials) -> ConfigFlowResult | str:
        """Create or update the entry, or return an error."""
        data = {
            CONF_MESH_NAME: mesh.name,
            CONF_MESH_PASSWORD: mesh.password,
            CONF_MESH_KEY: mesh.key,
        }
        await self.async_set_unique_id(mesh.name)
        if self.source == SOURCE_RECONFIGURE:
            entry = self._get_reconfigure_entry()
            self._abort_if_unique_id_mismatch(reason="wrong_mesh")
            known = entry.data[CONF_MESH_PASSWORD] == mesh.password
        else:
            entry = None
            known = False
            self._abort_if_unique_id_configured()
        if not known and (
            error := await self._async_validate(mesh.name, mesh.password)
        ):
            return error
        if entry:
            return self.async_update_reload_and_abort(entry, data=data)
        return self.async_create_entry(title=f"AwoX {mesh.name}", data=data)

    async def async_step_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Read the credentials from the account, which is not stored."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                meshes = await async_fetch_credentials(
                    async_get_clientsession(self.hass),
                    user_input[CONF_USERNAME].strip(),
                    user_input[CONF_PASSWORD],
                )
            except CloudLoginError:
                errors["base"] = "cloud_login"
            except CloudError as err:
                _LOGGER.warning("AwoX cloud: %s", err)
                errors["base"] = "cloud_error"
            else:
                if self.source == SOURCE_RECONFIGURE:
                    # The password in use tells which of the meshes is meant
                    data = self._get_reconfigure_entry().data
                    found = sorted({mesh.name for mesh in meshes})
                    meshes = [
                        mesh
                        for mesh in meshes
                        if mesh.name.strip().casefold()
                        == data[CONF_MESH_NAME].strip().casefold()
                    ]
                    meshes.sort(
                        key=lambda mesh: mesh.password != data[CONF_MESH_PASSWORD]
                    )
                    if not meshes:
                        _LOGGER.warning(
                            "The AwoX account has the meshes %s, not %s",
                            found,
                            data[CONF_MESH_NAME],
                        )
                        return self.async_abort(
                            reason="wrong_mesh_cloud",
                            description_placeholders={
                                "found": ", ".join(found),
                                "mesh_name": data[CONF_MESH_NAME],
                            },
                        )
                    meshes = [
                        mesh._replace(name=data[CONF_MESH_NAME]) for mesh in meshes
                    ]
                for mesh in meshes:
                    result = await self._async_finish(mesh)
                    if not isinstance(result, str):
                        return result
                    errors.setdefault("base", result)
        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): TextSelector(
                    TextSelectorConfig(
                        type=TextSelectorType.EMAIL, autocomplete="username"
                    )
                ),
                vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
            }
        )
        suggested = {CONF_USERNAME: (user_input or {}).get(CONF_USERNAME, "")}
        return self.async_show_form(
            step_id="cloud",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for name, password and key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            mesh = MeshCredentials(
                user_input[CONF_MESH_NAME].strip(),
                user_input[CONF_MESH_PASSWORD],
                user_input.get(CONF_MESH_KEY, "").strip(),
            )
            for field, value in zip(
                (CONF_MESH_NAME, CONF_MESH_PASSWORD, CONF_MESH_KEY), mesh, strict=True
            ):
                if len(value.encode()) > MAX_LENGTH:
                    errors[field] = "too_long"
            if not errors:
                result = await self._async_finish(mesh)
                if not isinstance(result, str):
                    return result
                errors["base"] = result

        names = async_mesh_names(self.hass)
        if self.source == SOURCE_RECONFIGURE:
            names = [self._get_reconfigure_entry().data[CONF_MESH_NAME]]
        schema = vol.Schema(
            {
                vol.Required(CONF_MESH_NAME): SelectSelector(
                    SelectSelectorConfig(
                        options=names,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(CONF_MESH_PASSWORD): PASSWORD_SELECTOR,
                vol.Optional(CONF_MESH_KEY): PASSWORD_SELECTOR,
            }
        )
        suggested = user_input or ({CONF_MESH_NAME: names[0]} if names else {})
        return self.async_show_form(
            step_id="manual",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle rejected credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._async_validate(
                entry.data[CONF_MESH_NAME], user_input[CONF_MESH_PASSWORD]
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {vol.Required(CONF_MESH_PASSWORD): PASSWORD_SELECTOR}
            ),
            description_placeholders={"mesh_name": entry.data[CONF_MESH_NAME]},
            errors=errors,
        )


class AwoxOptionsFlow(OptionsFlow):
    """Add a lamp to the mesh."""

    def __init__(self) -> None:
        """Initialize the flow."""
        self._lamps: dict[str, str] = {}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Look for lamps that belong to no mesh."""
        if not self.config_entry.data.get(CONF_MESH_KEY):
            return self.async_abort(reason="no_mesh_key")
        errors: dict[str, str] = {}
        if user_input is not None:
            # They are only visible for a short time after power on
            for attempt in range(SEARCH_ATTEMPTS):
                if attempt:
                    await asyncio.sleep(SEARCH_DELAY)
                if lamps := async_entry_lamps(self.hass, UNPAIRED_NAME):
                    self._lamps = {address: self._label(address) for address in lamps}
                    return await self.async_step_lamp()
            errors["base"] = "no_unpaired"
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema({}), errors=errors
        )

    def _label(self, address: str) -> str:
        identity = async_identify(self.hass, address[6:])
        product = get_product(identity[1] if identity else 0).name
        registry = dr.async_get(self.hass)
        for device in registry.devices.values():
            if any(
                kind == dr.CONNECTION_ZIGBEE and value.upper().startswith(address)
                for kind, value in device.connections
            ):
                return f"{device.name_by_user or device.name} ({product}, {address})"
        return f"{product} ({address})"

    async def async_step_lamp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add the chosen lamp."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self.config_entry.data
            address = user_input[CONF_ADDRESS]
            connection = LampConnection(
                self.hass, address, UNPAIRED_NAME, UNPAIRED_PASSWORD
            )
            try:
                await connection.connect()
                await connection.join_mesh(
                    data[CONF_MESH_NAME], data[CONF_MESH_PASSWORD], data[CONF_MESH_KEY]
                )
            except CONNECTION_ERRORS as err:
                _LOGGER.warning("Lamp %s was not added: %r", address, err)
                errors["base"] = "pairing_failed"
            else:
                return self.async_abort(
                    reason="lamp_added",
                    description_placeholders={"lamp": self._lamps[address]},
                )
            finally:
                await connection.disconnect()
        return self.async_show_form(
            step_id="lamp",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=address, label=label)
                                for address, label in self._lamps.items()
                            ],
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
            errors=errors,
        )
