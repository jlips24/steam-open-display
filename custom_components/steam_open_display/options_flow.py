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
from .artwork.layouts import ScreenLayout
from .artwork.profiles import ColorProfile
from .artwork.provider import ArtworkProvider
from .artwork.validation import validate_credentials


class SteamOpenDisplayOptionsFlow(OptionsFlowWithReload):
    """Configure Steam Open Display options."""

    @property
    def _values(self):
        values = {
            **C.DEFAULT_ARTWORK_OPTIONS,
            C.CONF_ACHIEVEMENT_REFRESH_INTERVAL:
                C.DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL,
            **self.config_entry.options,
        }

        values.setdefault(
            C.CONF_LOGO_PROVIDER,
            values[C.CONF_ARTWORK_PROVIDER],
        )

        return values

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
        data = {
            **self.config_entry.options,
            C.CONF_LOGO_PROVIDER:
                self._values[C.CONF_LOGO_PROVIDER],
            **updates,
        }

        # Remove obsolete beta.1 and beta.2 controls.
        for key in (
            C.CONF_ARTWORK_FORMAT,
            C.CONF_LOGO_POSITION,
            C.CONF_LOGO_WIDTH,
            C.CONF_ACHIEVEMENT_OVERLAY_WIDTH,
        ):
            data.pop(key, None)

        return self.async_create_entry(
            title="",
            data=data,
        )

    def _validate(self, updates):
        return parse_artwork_options({
            **self._values,
            **updates,
        })

    @staticmethod
    def _normalize_numbers(updates, keys):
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

    @staticmethod
    def _uses_artwork(values):
        return (
            values[C.CONF_SCREEN_LAYOUT]
            != ScreenLayout.ACHIEVEMENTS.value
        )

    @staticmethod
    def _uses_logo(values):
        layout = values[C.CONF_SCREEN_LAYOUT]

        return (
            layout == ScreenLayout.ACHIEVEMENTS.value
            or (
                layout == ScreenLayout.CLASSIC.value
                and values[C.CONF_LOGO_ENABLED]
            )
        )

    def _requires_api_key(self, values):
        if not values[C.CONF_ARTWORK_ENABLED]:
            return False

        return (
            (
                self._uses_artwork(values)
                and values[C.CONF_ARTWORK_PROVIDER]
                == ArtworkProvider.STEAMGRIDDB.value
            )
            or (
                self._uses_logo(values)
                and values[C.CONF_LOGO_PROVIDER]
                == ArtworkProvider.STEAMGRIDDB.value
            )
        )

    async def async_step_init(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "provider",
                "steamgriddb",
                "output",
                "artwork",
                "achievements",
            ],
        )

    async def async_step_provider(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        values = self._values
        errors = {}

        if user_input is not None:
            updates = dict(user_input)
            values = {**values, **updates}

            try:
                layout = ScreenLayout(
                    values[C.CONF_SCREEN_LAYOUT]
                )

                if type(values[C.CONF_ARTWORK_ENABLED]) is not bool:
                    raise ValueError("Invalid enabled setting")

            except (ValueError, TypeError, KeyError):
                errors["base"] = "invalid_settings"

            else:
                self._provider_updates = updates

                if not values[C.CONF_ARTWORK_ENABLED]:
                    try:
                        self._validate(updates)
                    except (ValueError, TypeError, KeyError):
                        errors["base"] = "invalid_settings"
                    else:
                        return self._save(updates)

                else:
                    return await self.async_step_sources()

        return self._show(
            "provider",
            [
                self._boolean(
                    C.CONF_ARTWORK_ENABLED,
                    values,
                ),
                self._select(
                    C.CONF_SCREEN_LAYOUT,
                    values,
                    [item.value for item in ScreenLayout],
                ),
            ],
            errors,
        )

    async def async_step_sources(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        pending = getattr(
            self,
            "_provider_updates",
            {},
        )

        values = {
            **self._values,
            **pending,
        }

        errors = {}

        if user_input is not None:
            updates = {
                **pending,
                **user_input,
            }

            values = {
                **values,
                **updates,
            }

            if (
                self._requires_api_key(values)
                and not values[C.CONF_STEAMGRIDDB_API_KEY]
            ):
                self._provider_updates = updates
                return await self.async_step_steamgriddb()

            try:
                self._validate(updates)

            except (ValueError, TypeError, KeyError):
                errors["base"] = "invalid_settings"

            else:
                return self._save(updates)

        fields = []
        providers = [
            item.value for item in ArtworkProvider
        ]

        if self._uses_artwork(values):
            fields.append(
                self._select(
                    C.CONF_ARTWORK_PROVIDER,
                    values,
                    providers,
                )
            )

        layout = values[C.CONF_SCREEN_LAYOUT]

        if layout == ScreenLayout.CLASSIC.value:
            fields.append(
                self._boolean(
                    C.CONF_LOGO_ENABLED,
                    values,
                )
            )

        if layout in (
            ScreenLayout.CLASSIC.value,
            ScreenLayout.ACHIEVEMENTS.value,
        ):
            fields.append(
                self._select(
                    C.CONF_LOGO_PROVIDER,
                    values,
                    providers,
                )
            )

        return self._show(
            "sources",
            fields,
            errors,
        )

    async def async_step_steamgriddb(
        self,
        user_input=None,
    ) -> ConfigFlowResult:
        pending = getattr(
            self,
            "_provider_updates",
            {},
        )

        values = {
            **self._values,
            **pending,
        }

        errors = {}

        if user_input is not None:
            remove_key = user_input.get(
                "remove_api_key",
                False,
            )

            key = user_input.get(
                C.CONF_STEAMGRIDDB_API_KEY,
                "",
            )

            if not isinstance(key, str):
                errors[C.CONF_STEAMGRIDDB_API_KEY] = (
                    "invalid_api_key"
                )

            else:
                key = key.strip()

                if remove_key:
                    key = ""
                elif not key:
                    key = values[C.CONF_STEAMGRIDDB_API_KEY]

                updates = {
                    **pending,
                    C.CONF_STEAMGRIDDB_API_KEY: key,
                }

                combined = {
                    **values,
                    **updates,
                }

                if self._requires_api_key(combined) and not key:
                    errors[C.CONF_STEAMGRIDDB_API_KEY] = (
                        "api_key_required"
                    )

                if not errors:
                    try:
                        self._validate(updates)
                    except (ValueError, TypeError, KeyError):
                        errors["base"] = "invalid_settings"

                if not errors and key:
                    error = await validate_credentials(
                        async_get_clientsession(self.hass),
                        key,
                    )

                    if error:
                        errors[C.CONF_STEAMGRIDDB_API_KEY] = (
                            error
                        )

                if not errors:
                    return self._save(updates)

        return self._show(
            "steamgriddb",
            [
                (
                    probatio.Optional(
                        C.CONF_STEAMGRIDDB_API_KEY,
                        default="",
                    ),
                    selector.TextSelector(
                        config=selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD,
                        )
                    ),
                ),
                (
                    probatio.Optional(
                        "remove_api_key",
                        default=False,
                    ),
                    selector.BooleanSelector(),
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
                errors["base"] = "invalid_settings"

            else:
                return self._save(updates)

            values = {**values, **updates}

        minimum = (
            1
            if values[C.CONF_SCREEN_LAYOUT]
            == ScreenLayout.CLASSIC.value
            else 32
        )

        fields = [
            self._number(
                C.CONF_OUTPUT_WIDTH,
                values,
                minimum,
                MAX_OUTPUT_DIMENSION,
                unit="px",
            ),
            self._number(
                C.CONF_OUTPUT_HEIGHT,
                values,
                minimum,
                MAX_OUTPUT_DIMENSION,
                unit="px",
            ),
            self._select(
                C.CONF_COLOR_PROFILE,
                values,
                [item.value for item in ColorProfile],
            ),
        ]

        if self._uses_artwork(values):
            fields.extend([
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
            ])

        return self._show(
            "output",
            fields,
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

        layout = ScreenLayout(
            values[C.CONF_SCREEN_LAYOUT]
        )

        has_key = bool(
            values[C.CONF_STEAMGRIDDB_API_KEY]
        )

        grid_artwork = (
            self._uses_artwork(values)
            and (
                has_key
                or values[C.CONF_ARTWORK_PROVIDER]
                == ArtworkProvider.STEAMGRIDDB.value
            )
        )

        grid_logo = (
            self._uses_logo(values)
            and (
                has_key
                or values[C.CONF_LOGO_PROVIDER]
                == ArtworkProvider.STEAMGRIDDB.value
            )
        )

        fields = []

        if grid_artwork:
            styles = [
                style for style in ARTWORK_STYLES
                if (
                    layout == ScreenLayout.CLASSIC
                    or style != "no_logo"
                )
            ]

            values[C.CONF_ARTWORK_STYLES] = [
                style
                for style in values[C.CONF_ARTWORK_STYLES]
                if style in styles
            ]

            fields.append(
                self._select(
                    C.CONF_ARTWORK_STYLES,
                    values,
                    styles,
                    multiple=True,
                )
            )

        if grid_logo:
            fields.append(
                self._select(
                    C.CONF_LOGO_STYLE,
                    values,
                    LOGO_STYLES,
                )
            )

        if (
            layout == ScreenLayout.CLASSIC
            and self._uses_logo(values)
        ):
            fields.append(
                self._boolean(
                    C.CONF_LOGO_SHADOW,
                    values,
                )
            )

        if self._uses_artwork(values):
            for key in (
                C.CONF_BRIGHTNESS,
                C.CONF_CONTRAST,
                C.CONF_SATURATION,
            ):
                fields.append(
                    self._number(
                        key,
                        values,
                        0,
                        300,
                        slider=True,
                        unit="%",
                    )
                )

        if grid_artwork or grid_logo:
            for key in (
                C.CONF_ALLOW_NSFW,
                C.CONF_ALLOW_HUMOR,
                C.CONF_ALLOW_EPILEPSY,
            ):
                fields.append(
                    self._boolean(key, values)
                )

        if not fields:
            return self.async_abort(
                reason="no_artwork_settings"
            )

        return self._show(
            "artwork",
            fields,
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
                raw = updates[
                    C.CONF_ACHIEVEMENT_REFRESH_INTERVAL
                ]

                if str(raw) not in {
                    str(value)
                    for value in C.ACHIEVEMENT_REFRESH_INTERVALS
                }:
                    raise ValueError("Invalid interval")

                updates[
                    C.CONF_ACHIEVEMENT_REFRESH_INTERVAL
                ] = int(raw)

            except (ValueError, TypeError, KeyError):
                errors[
                    C.CONF_ACHIEVEMENT_REFRESH_INTERVAL
                ] = "invalid_refresh_interval"

            if not errors:
                try:
                    self._validate(updates)
                except (ValueError, TypeError, KeyError):
                    errors["base"] = "invalid_settings"

            if not errors:
                return self._save(updates)

            values = {**values, **updates}

        values[C.CONF_ACHIEVEMENT_REFRESH_INTERVAL] = str(
            values[C.CONF_ACHIEVEMENT_REFRESH_INTERVAL]
        )

        fields = []

        if (
            values[C.CONF_SCREEN_LAYOUT]
            != ScreenLayout.ACHIEVEMENTS.value
        ):
            fields.append(
                self._boolean(
                    C.CONF_ACHIEVEMENT_OVERLAY_ENABLED,
                    values,
                )
            )

        fields.append(
            self._select(
                C.CONF_ACHIEVEMENT_REFRESH_INTERVAL,
                values,
                [
                    str(value)
                    for value in C.ACHIEVEMENT_REFRESH_INTERVALS
                ],
            )
        )

        return self._show(
            "achievements",
            fields,
            errors,
        )
