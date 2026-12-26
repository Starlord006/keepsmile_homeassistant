from __future__ import annotations
import logging
import voluptuous as vol
from typing import Any
from .bjled import BJLEDInstance
from .const import DOMAIN

from homeassistant.const import CONF_MAC
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.components.light import (
    PLATFORM_SCHEMA,
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,

    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)

from homeassistant.helpers import device_registry

LOGGER = logging.getLogger(__name__)
PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend({vol.Required(CONF_MAC): cv.string})

async def async_setup_entry(hass, config_entry, async_add_devices):
    instance = hass.data[DOMAIN][config_entry.entry_id]
    await instance.update()
    entities = [BJLEDLight(instance, config_entry.data["name"], config_entry.entry_id)]
    if instance.is_dual_zone:
        entities.append(
            BJLEDBottomLight(instance, config_entry.data["name"], config_entry.entry_id)
        )
    async_add_devices(entities)

class BJLEDLight(LightEntity, RestoreEntity):
    def __init__(
        self, bjledinstance: BJLEDInstance, name: str, entry_id: str
    ) -> None:
        self._instance = bjledinstance
        self._entry_id = entry_id
        if bjledinstance.is_dual_zone:
            self._attr_supported_color_modes = {ColorMode.RGB, ColorMode.COLOR_TEMP}
        else:
            self._attr_supported_color_modes = {ColorMode.RGB}
        self._attr_min_color_temp_kelvin = 2700
        self._attr_max_color_temp_kelvin = 6500
        self._color_temp_kelvin = 4000
        self._attr_supported_features = LightEntityFeature.EFFECT | LightEntityFeature.FLASH
        self._attr_brightness_step_pct = 10
        self._attr_name = name
        self._attr_unique_id = self._instance.mac
        
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self._instance._is_on = last.state == "on"
            if last.attributes.get("brightness"):
                self._instance._brightness = last.attributes["brightness"]
            if last.attributes.get("rgb_color"):
                self._instance._rgb_color = tuple(last.attributes["rgb_color"])
            if last.attributes.get("color_temp_kelvin"):
                self._color_temp_kelvin = last.attributes["color_temp_kelvin"]
            # Restore the actual mode into the instance state so the
            # first turn_on after restart resends white or RGB correctly
            # instead of the initial-state RGB color.
            from .cheshire.generic.command import RGBCommand, WhiteCommand, BrightnessCommand, EffectCommand
            from .cheshire.generic.effect import Effect
            bri = self._instance._brightness or 254
            self._instance._state.update(BrightnessCommand(bri))
            self._instance._state.update(EffectCommand(Effect.NONE))
            if last.attributes.get("color_mode") == "color_temp":
                kelvin = self._color_temp_kelvin
                white = int(230 - (kelvin - 2700) * (230 - 38) / (6500 - 2700))
                self._instance._state.state.pop('RGBCommand', None)
                self._instance._state.update(WhiteCommand(white))
                self._instance._color_mode = ColorMode.COLOR_TEMP
            elif last.attributes.get("rgb_color"):
                self._instance._state.state.pop('WhiteCommand', None)
                self._instance._state.update(RGBCommand(*tuple(last.attributes["rgb_color"])))
                self._instance._color_mode = ColorMode.RGB

    @property
    def available(self):
        # return self._instance.is_on != None
        return True # We don't know if this is working or not because there is zero feedback from the light, so assume yes

    @property
    def brightness(self):
        return self._instance.brightness
    
    @property
    def rgb_color(self):
        return self._instance.rgb_color
    
    @property
    def color_temp_kelvin(self):
        return self._color_temp_kelvin

    @property
    def is_on(self) -> bool | None:
        return self._instance.is_on

    @property
    def effect_list(self):
        return self._instance.effect_list

    @property
    def effect(self):
        return self._instance._effect

    @property
    def supported_features(self) -> int:
        """Flag supported features."""
        return self._attr_supported_features

    @property
    def supported_color_modes(self) -> int:
        """Flag supported color modes."""
        return self._attr_supported_color_modes

    @property
    def color_mode(self):
        """Return the color mode of the light."""
        return self._instance._color_mode

    @property
    def device_info(self):
        """Return device info."""
        return DeviceInfo(
            identifiers={
                (DOMAIN, self._instance.mac)
            },
            name=self.name,
            connections={(device_registry.CONNECTION_NETWORK_MAC, self._instance.mac)},
        )

    @property
    def should_poll(self):
        return False

    async def async_turn_on(self, **kwargs: Any) -> None:
        if not self.is_on:
            await self._instance.turn_on()
                
        if ATTR_BRIGHTNESS in kwargs and kwargs[ATTR_BRIGHTNESS] != self.brightness:
            self._brightness = kwargs[ATTR_BRIGHTNESS]
            await self._instance.set_brightness_local(kwargs[ATTR_BRIGHTNESS])
               
        if ATTR_RGB_COLOR in kwargs:
            if kwargs[ATTR_RGB_COLOR] != self.rgb_color:
                self._effect = None
                bri = kwargs[ATTR_BRIGHTNESS] if ATTR_BRIGHTNESS in kwargs else None
                await self._instance.set_rgb_color(kwargs[ATTR_RGB_COLOR], bri)
        
        if ATTR_COLOR_TEMP_KELVIN in kwargs:
            kelvin = kwargs[ATTR_COLOR_TEMP_KELVIN]
            self._color_temp_kelvin = kelvin
            self._effect = None
            white = int(230 - (kelvin - 2700) * (230 - 38) / (6500 - 2700))
            bri = kwargs[ATTR_BRIGHTNESS] if ATTR_BRIGHTNESS in kwargs else None
            await self._instance.set_white(white, bri)

        if ATTR_EFFECT in kwargs:
            if kwargs[ATTR_EFFECT] != self.effect:
                self._effect = kwargs[ATTR_EFFECT]
                await self._instance.set_effect(kwargs[ATTR_EFFECT])
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._instance.turn_off()
        self.async_write_ha_state()

    async def async_set_effect(self, effect: str) -> None:
        self._effect = effect
        await self._instance.set_effect(effect)
        self.async_write_ha_state()
    
    async def async_update(self) -> None:
        await self._instance.update()
        self.async_write_ha_state()


class BJLEDBottomLight(LightEntity, RestoreEntity):
    """Bottom zone on/off light for dual-zone lamps (KS05)."""

    def __init__(self, bjledinstance: BJLEDInstance, name: str, entry_id: str) -> None:
        self._instance = bjledinstance
        self._entry_id = entry_id
        self._attr_supported_color_modes = {ColorMode.ONOFF}
        self._attr_name = f"{name} bas"
        self._attr_unique_id = f"{self._instance.mac}_bottom"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self._instance._bottom_on = last.state == "on"

    @property
    def available(self):
        return True

    @property
    def is_on(self) -> bool | None:
        return self._instance.bottom_on

    @property
    def color_mode(self):
        return ColorMode.ONOFF

    @property
    def device_info(self):
        return DeviceInfo(
            identifiers={(DOMAIN, self._instance.mac)},
            connections={(device_registry.CONNECTION_NETWORK_MAC, self._instance.mac)},
        )

    @property
    def should_poll(self):
        return False

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._instance.set_bottom(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._instance.set_bottom(False)
        self.async_write_ha_state()
