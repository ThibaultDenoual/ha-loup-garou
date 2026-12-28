"""The room's lights on Home Assistant's own light platform: its services, its
filtering of what each light can take, and its state restoring."""
from __future__ import annotations

import pytest
from homeassistant.components.light import ColorMode, LightEntity, LightEntityFeature
from homeassistant.helpers.entity_component import DATA_INSTANCES
from homeassistant.setup import async_setup_component

from custom_components.loup_garou.loup_garou import lights as lights_module
from custom_components.loup_garou.loup_garou.lights import RoomLights

WARM_WHITE_AS_RGB = pytest.approx((255, 167, 88), abs=1)


class Lamp(LightEntity):
    """Keeps its look while off, as real lights do."""

    _attr_should_poll = False
    _attr_supported_features = LightEntityFeature.TRANSITION | LightEntityFeature.EFFECT
    _attr_min_color_temp_kelvin = 2000
    _attr_max_color_temp_kelvin = 6500

    def __init__(self, name, on, modes, mode, effects=None, **look) -> None:
        self.entity_id = f"light.{name}"
        self._attr_name = self._attr_unique_id = name
        self._attr_is_on = on
        self._attr_supported_color_modes = modes
        self._attr_color_mode = mode
        self._attr_effect_list = effects
        self.effects_shown = []
        self._take(look)

    def _take(self, look) -> None:
        for key, mode in {
            "brightness": None, "effect": None,
            "rgb_color": ColorMode.RGB, "xy_color": ColorMode.XY,
            "color_temp_kelvin": ColorMode.COLOR_TEMP,
        }.items():
            if key in look:
                setattr(self, f"_attr_{key}", look[key])
                self._attr_color_mode = mode or self._attr_color_mode

    @property
    def look(self) -> dict:
        color = {
            ColorMode.RGB: self._attr_rgb_color, ColorMode.XY: self._attr_xy_color,
            ColorMode.COLOR_TEMP: self._attr_color_temp_kelvin,
        }[self._attr_color_mode]
        return {
            "on": self._attr_is_on, "color": color,
            "brightness": self._attr_brightness, "effect": self._attr_effect,
        }

    async def async_turn_on(self, **look) -> None:
        self._attr_is_on = True
        self._take(look)
        self.effects_shown.append(self._attr_effect)
        self.async_write_ha_state()

    async def async_turn_off(self, **_) -> None:
        self._attr_is_on = False
        self.async_write_ha_state()


@pytest.fixture
async def room(hass, monkeypatch, request):
    """A strip running an effect and a white lamp, both on or both off."""
    monkeypatch.setattr(lights_module, "sleep", lambda _: hass.async_block_till_done())
    assert await async_setup_component(hass, "light", {})
    lamps = [
        Lamp("strip", request.param, {ColorMode.RGB}, ColorMode.RGB, ["Aurora", "Solid"],
             rgb_color=(0, 200, 10), brightness=80, effect="Aurora"),
        Lamp("lamp", request.param, {ColorMode.XY, ColorMode.COLOR_TEMP}, ColorMode.COLOR_TEMP,
             color_temp_kelvin=4000, brightness=180),
    ]
    await hass.data[DATA_INSTANCES]["light"].async_add_entities(lamps)
    await hass.async_block_till_done()
    return RoomLights(hass, [lamp.entity_id for lamp in lamps]), lamps


async def play(hass, room) -> None:
    for scene in ("night", "wolf_wake", "death"):
        await room.scene(scene)
        await hass.async_block_till_done()


@pytest.mark.parametrize("room", [True], indirect=True)
async def test_lights_that_were_on_get_their_look_back(hass, room):
    room, lamps = room
    before = [lamp.look for lamp in lamps]
    await play(hass, room)
    assert [lamp.look for lamp in lamps] != before
    await room.restore()
    assert [lamp.look for lamp in lamps] == before


@pytest.mark.parametrize("room", [False], indirect=True)
async def test_lights_that_were_off_go_off_on_a_warm_white(hass, room):
    room, (strip, lamp) = room
    await play(hass, room)
    assert strip.effects_shown == ["Solid"] * 3
    await room.restore()
    half = {"on": False, "brightness": 128}
    assert strip.look == {**half, "color": WARM_WHITE_AS_RGB, "effect": "Solid"}
    assert lamp.look == {**half, "color": 2700, "effect": None}
