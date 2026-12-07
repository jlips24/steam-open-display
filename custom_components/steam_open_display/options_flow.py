"""Options flow for Steam Open Display."""

import probatio

from homeassistant.config_entries import (
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import (
    async_get_clientsession,
)

from . import const as C

from .artwork.config import (
    ARTWORK_STYLES,
    LOGO_STYLES,
    MAX_OUTPUT_DIMENSION,
    parse_artwork_options,
)
from .artwork.composition import LogoPosition
from .artwork.profiles import ColorProfile
from .artwork.steamgriddb import ArtworkFormat
from .artwork.validation import validate_credentials


class SteamOpenDisplayOptionsFlow(OptionsFlowWithReload):
    """Configure Steam Open Display options."""

    @property
    def _values(self):
        return {
            **C.DEFAULT_ARTWORK_OPTIONS,
            C.CONF_ACHIEVEMENT_REFRESH_INTERVAL:
                C.DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL,
            **self.config_entry.options,
        }

    def _boolean(self, key, values):
        return (
            probatio.Required(key, default=values[key]),
            selector.BooleanSelector(),
        )

    def _number(
        self,
        key,
        values,
        minimum,
        maximum,
        *,
        slider=False,
        unit=None,
    ):
        config = {
            "min": minimum,
            "max": maximum,
            "step": 1,
            "mode": (
                selector.NumberSelectorMode.SLIDER
                if slider
                else selector.NumberSelectorMode.BOX
            ),
        }

        if unit is not None:
            config["unit_of_measurement"] = unit

        return (
            probatio.Required(key, default=values[key]),
            selector.NumberSelector(
                config=selector.NumberSelectorConfig(
                    **config
                )
            ),
        )

    def _select(
        self,
        key,
        values,
        choices,
        *,
        multiple=False,
    ):
        return (
            probatio.Required(key, default=values[key]),
            selector.SelectSelector(
                config=selector.SelectSelectorConfig(
                    options=list(choices),
                    multiple=multiple,
                    translation_key=key,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        )

    def _show(self, step, fields, errors=None):
        return self.async_show_form(
            step_id=step,
            data_schema=probatio.Schema(dict(fields)),
            errors=errors or {},
        )

    def _save(self, updates):
        return self.async_create_entry(
            title="",
            data={
                **self.config_entry.options,
                **updates,
            },
        )

    def _validate(self, updates):
        parse_artwork_options({
            **self.config_entry.options,
            **updates,
        })

    @staticmethod
    def _normalize_numbers(updates, keys):
        """Normalize whole-number values from HA selectors."""

        for key in keys:
            if key not in updates:
                continue

            value = updates[key]

            if (
                type(value) not in (int, float)
                or not float(value).is_integer()
            ):
                raise ValueError("Expected whole number")

            updates[key] = int(value)

    async def async_step_init(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "steamgriddb",
                "output",
                "artwork",
                "achievements",
            ],
        )

    async def async_step_steamgriddb(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        values = self._values
        errors = {}

        if user_input is not None:
            updates = dict(user_input)

            key = updates.get(
                C.CONF_STEAMGRIDDB_API_KEY,
                "",
            )

            if isinstance(key, str):
                key = key.strip()

            updates[C.CONF_STEAMGRIDDB_API_KEY] = key

            enabled = updates.get(
                C.CONF_ARTWORK_ENABLED,
                False,
            )

            if enabled and not key:
                errors[C.CONF_STEAMGRIDDB_API_KEY] = (
                    "api_key_required"
                )
            else:
                try:
                    self._validate(updates)
                except (ValueError, TypeError, KeyError):
                    errors["base"] = "invalid_settings"

            if not errors and enabled:
                # Validate on explicit submission of this
                # category, including retries of revoked keys.
                error = await validate_credentials(
                    async_get_clientsession(self.hass),
                    key,
                )

                if error:
                    errors[C.CONF_STEAMGRIDDB_API_KEY] = error

            if not errors:
                return self._save(updates)

            values = {**values, **updates}

        return self._show(
            "steamgriddb",
            [
                self._boolean(
                    C.CONF_ARTWORK_ENABLED,
                    values,
                ),
                (
                    probatio.Optional(
                        C.CONF_STEAMGRIDDB_API_KEY,
                        default=values[
                            C.CONF_STEAMGRIDDB_API_KEY
                        ],
                    ),
                    selector.TextSelector(
                        config=selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD,
                        )
                    ),
                ),
            ],
            errors,
        )

    async def async_step_output(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        values = self._values
        errors = {}

        if user_input is not None:
            updates = dict(user_input)

            try:
                self._normalize_numbers(
                    updates,
                    (
                        C.CONF_OUTPUT_WIDTH,
                        C.CONF_OUTPUT_HEIGHT,
                        C.CONF_DIFFUSION_STRENGTH,
                    ),
                )

                self._validate(updates)

            except (ValueError, TypeError, KeyError):
                errors["base"] = "invalid_output_settings"

            else:
                return self._save(updates)

            values = {**values, **updates}

        return self._show(
            "output",
            [
                self._number(
                    C.CONF_OUTPUT_WIDTH,
                    values,
                    1,
                    MAX_OUTPUT_DIMENSION,
                    unit="px",
                ),
                self._number(
                    C.CONF_OUTPUT_HEIGHT,
                    values,
                    1,
                    MAX_OUTPUT_DIMENSION,
                    unit="px",
                ),
                self._select(
                    C.CONF_COLOR_PROFILE,
                    values,
                    [profile.value for profile in ColorProfile],
                ),
                self._boolean(
                    C.CONF_DIFFUSION_ENABLED,
                    values,
                ),
                self._number(
                    C.CONF_DIFFUSION_STRENGTH,
                    values,
                    0,
                    100,
                    slider=True,
                    unit="%",
                ),
            ],
            errors,
        )

    async def async_step_artwork(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        values = self._values
        errors = {}

        if user_input is not None:
            updates = dict(user_input)

            try:
                self._normalize_numbers(
                    updates,
                    (
                        C.CONF_LOGO_WIDTH,
                        C.CONF_BRIGHTNESS,
                        C.CONF_CONTRAST,
                        C.CONF_SATURATION,
                    ),
                )

                self._validate(updates)

            except (ValueError, TypeError, KeyError):
                errors["base"] = "invalid_artwork_settings"

            else:
                return self._save(updates)

            values = {**values, **updates}

        return self._show(
            "artwork",
            [
                self._select(
                    C.CONF_ARTWORK_FORMAT,
                    values,
                    [item.value for item in ArtworkFormat],
                ),
                self._select(
                    C.CONF_ARTWORK_STYLES,
                    values,
                    ARTWORK_STYLES,
                    multiple=True,
                ),
                self._boolean(
                    C.CONF_LOGO_ENABLED,
                    values,
                ),
                self._select(
                    C.CONF_LOGO_STYLE,
                    values,
                    LOGO_STYLES,
                ),
                self._select(
                    C.CONF_LOGO_POSITION,
                    values,
                    [item.value for item in LogoPosition],
                ),
                self._number(
                    C.CONF_LOGO_WIDTH,
                    values,
                    1,
                    100,
                    slider=True,
                    unit="%",
                ),
                self._boolean(
                    C.CONF_LOGO_SHADOW,
                    values,
                ),
                self._number(
                    C.CONF_BRIGHTNESS,
                    values,
                    0,
                    300,
                    slider=True,
                    unit="%",
                ),
                self._number(
                    C.CONF_CONTRAST,
                    values,
                    0,
                    300,
                    slider=True,
                    unit="%",
                ),
                self._number(
                    C.CONF_SATURATION,
                    values,
                    0,
                    300,
                    slider=True,
                    unit="%",
                ),
                self._boolean(
                    C.CONF_ALLOW_NSFW,
                    values,
                ),
                self._boolean(
                    C.CONF_ALLOW_HUMOR,
                    values,
                ),
                self._boolean(
                    C.CONF_ALLOW_EPILEPSY,
                    values,
                ),
            ],
            errors,
        )

    async def async_step_achievements(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        values = self._values
        errors = {}

        if user_input is not None:
            updates = dict(user_input)

            try:
                interval = int(
                    updates[
                        C.CONF_ACHIEVEMENT_REFRESH_INTERVAL
                    ]
                )

                if interval not in C.ACHIEVEMENT_REFRESH_INTERVALS:
                    raise ValueError("Invalid interval")

                updates[
                    C.CONF_ACHIEVEMENT_REFRESH_INTERVAL
                ] = interval

            except (ValueError, TypeError, KeyError):
                errors[
                    C.CONF_ACHIEVEMENT_REFRESH_INTERVAL
                ] = "invalid_refresh_interval"

            if not errors:
                try:
                    self._normalize_numbers(
                        updates,
                        (
                            C.CONF_ACHIEVEMENT_OVERLAY_WIDTH,
                        ),
                    )

                    self._validate(updates)

                except (ValueError, TypeError, KeyError):
                    errors["base"] = "invalid_settings"

            if not errors:
                return self._save(updates)

            values = {**values, **updates}

        values[C.CONF_ACHIEVEMENT_REFRESH_INTERVAL] = str(
            values[C.CONF_ACHIEVEMENT_REFRESH_INTERVAL]
        )

        return self._show(
            "achievements",
            [
                self._boolean(
                    C.CONF_ACHIEVEMENT_OVERLAY_ENABLED,
                    values,
                ),
                self._number(
                    C.CONF_ACHIEVEMENT_OVERLAY_WIDTH,
                    values,
                    1,
                    100,
                    slider=True,
                    unit="%",
                ),
                self._select(
                    C.CONF_ACHIEVEMENT_REFRESH_INTERVAL,
                    values,
                    [
                        str(value)
                        for value in C.ACHIEVEMENT_REFRESH_INTERVALS
                    ],
                ),
            ],
            errors,
        )
