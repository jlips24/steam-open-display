"""Configuration flow for Steam Open Display."""

from collections.abc import Mapping
import logging
from typing import Any

import aiohttp
import probatio

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigFlow,
    ConfigFlowResult,
    ConfigEntry,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import (
    async_get_clientsession,
)

from .const import (
    DOMAIN,
    CONF_REFRESH_TOKEN,
    CONF_STEAM_ID,
    CONF_ACHIEVEMENT_REFRESH_INTERVAL,
    DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL,
    ACHIEVEMENT_REFRESH_INTERVALS,
)
from .steam.auth import (
    AuthenticationError,
    SteamAuthenticator,
)
from .steam.client import get_steam_id
from .steam.models import SteamAuthenticationError
from .steam.validation import validate_token


_LOGGER = logging.getLogger(__name__)

AUTH_ERRORS = (
    AuthenticationError,
    aiohttp.ClientError,
    OSError,
    TimeoutError,
)


class SteamOpenDisplayConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle Steam Open Display setup."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> OptionsFlowWithReload:
        return SteamOpenDisplayOptionsFlow()

    def __init__(self):
        self._auth = None

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        return await self._async_begin_qr()

    async def _async_begin_qr(
        self,
        error=None,
    ) -> ConfigFlowResult:
        session = async_get_clientsession(self.hass)
        self._auth = SteamAuthenticator(session)

        try:
            await self._auth.connect()
            await self._auth.begin()

        except AUTH_ERRORS as exc:
            _LOGGER.warning(
                "Unable to start Steam authentication: %s",
                type(exc).__name__,
            )
            return self.async_abort(reason="cannot_connect")

        finally:
            await self._auth.close()

        return self._show_qr(error)

    def _show_qr(self, error=None) -> ConfigFlowResult:
        return self.async_show_form(
            step_id="scan",
            data_schema=probatio.Schema(
                {
                    probatio.Optional("qr_code"):
                        selector.QrCodeSelector(
                            config=selector.QrCodeSelectorConfig(
                                data=self._auth.challenge_url,
                                scale=6,
                                error_correction_level=(
                                    selector.QrErrorCorrectionLevel.QUARTILE
                                ),
                            )
                        )
                }
            ),
            errors={"base": error} if error else {},
        )

    async def async_step_scan(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        if self._auth is None:
            return await self._async_begin_qr()

        if user_input is None:
            return self._show_qr()

        auth = self._auth
        error = None
        token = None

        try:
            await auth.connect()
            token = await auth.poll_once()

        except TimeoutError:
            error = "qr_expired"

        except AUTH_ERRORS as exc:
            _LOGGER.warning(
                "Steam authentication failed: %s",
                type(exc).__name__,
            )
            error = "authentication_failed"

        finally:
            await auth.close()

        if error:
            return await self._async_begin_qr(error=error)

        if token is None:
            return self._show_qr(
                error="approval_pending"
            )

        try:
            steam_id = str(get_steam_id(token))
            await validate_token(token)

        except (
            SteamAuthenticationError,
            aiohttp.ClientError,
            OSError,
            TimeoutError,
            ValueError,
        ) as exc:
            _LOGGER.warning(
                "Steam token validation failed: %s",
                type(exc).__name__,
            )
            return await self._async_begin_qr(
                error="authentication_failed"
            )

        await self.async_set_unique_id(steam_id)

        data = {
            CONF_STEAM_ID: steam_id,
            CONF_REFRESH_TOKEN: token,
        }

        if self.source == SOURCE_REAUTH:
            self._abort_if_unique_id_mismatch(
                reason="wrong_account"
            )

            return self.async_update_reload_and_abort(
                self._get_reauth_entry(),
                data_updates=data,
            )

        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title=f"Steam ({steam_id})",
            data=data,
        )

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="reauth_confirm"
            )

        return await self._async_begin_qr()


class SteamOpenDisplayOptionsFlow(OptionsFlowWithReload):
    """Configure Steam Open Display options."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        errors = {}

        if user_input is not None:
            try:
                interval = int(
                    user_input[CONF_ACHIEVEMENT_REFRESH_INTERVAL]
                )

                if interval not in ACHIEVEMENT_REFRESH_INTERVALS:
                    raise ValueError("Invalid interval")

            except (ValueError, TypeError, KeyError):
                errors[CONF_ACHIEVEMENT_REFRESH_INTERVAL] = (
                    "invalid_refresh_interval"
                )

            else:
                return self.async_create_entry(
                    title="",
                    data={
                        **self.config_entry.options,
                        CONF_ACHIEVEMENT_REFRESH_INTERVAL: interval,
                    },
                )

        current = self.config_entry.options.get(
            CONF_ACHIEVEMENT_REFRESH_INTERVAL,
            DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL,
        )

        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_ACHIEVEMENT_REFRESH_INTERVAL,
                        default=str(current),
                    ): selector.SelectSelector(
                        config=selector.SelectSelectorConfig(
                            options=[
                                str(value)
                                for value in ACHIEVEMENT_REFRESH_INTERVALS
                            ],
                            translation_key="achievement_refresh_interval",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
            errors=errors,
        )
