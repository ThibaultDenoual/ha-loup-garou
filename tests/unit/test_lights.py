"""The room's lights: scenes, the show for each win, and giving them back."""
from __future__ import annotations

import asyncio
import random
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from loup_garou.const import LIGHT_SCENES, LIGHT_SHOWS
from loup_garou.loup_garou import lights as lights_module
from loup_garou.loup_garou.lights import RoomLights

LIGHTS = ["light.a", "light.b", "light.c"]


class FakeHass:
    """Lights that do as they are told, and a record of what they were told."""

    def __init__(self, **states):
        self.table = {f"light.{k}": v for k, v in states.items()}
        self.calls: list[dict] = []
        self.states = SimpleNamespace(get=self.table.get)
        self.services = SimpleNamespace(async_call=self._call)

    async def _call(self, domain, service, data, blocking=False):
        assert (domain, service) == ("light", "turn_on")
        self.calls.append(data)
        attributes = {**getattr(self.table.get(data["entity_id"]), "attributes", {}), **data}
        self.table[data["entity_id"]] = light("on", **attributes)

    def sent_to(self, entity_id):
        return [c for c in self.calls if c["entity_id"] == entity_id]


def light(state="on", **attributes):
    return SimpleNamespace(state=state, attributes=attributes)


def make(entities=LIGHTS, **states):
    hass = FakeHass(**(states or {"a": light(), "b": light(), "c": light()}))
    return RoomLights(hass, entities, rng=random.Random(7)), hass


@pytest.fixture
def given_back():
    """What restore() asks Home Assistant to put back."""
    with patch.object(lights_module, "async_reproduce_state", new_callable=AsyncMock) as helper:
        yield lambda: [state for call in helper.await_args_list for state in call.args[1]]


@pytest.fixture
def fast_show(monkeypatch):
    """Run a show without its real fades: `await fast_show(n)` lets n fades start."""
    waits: list[float] = []
    real_sleep = asyncio.sleep

    async def instant(seconds):
        waits.append(seconds)
        await real_sleep(0)

    monkeypatch.setattr(lights_module, "sleep", instant)

    async def fades(count):
        while len(waits) < count:
            await real_sleep(0)
        return waits

    return fades


# ── Scenes and effects ────────────────────────────────────────────────────────

async def test_a_scene_stops_a_running_effect():
    room, hass = make(
        a=light(effect="Aurora", effect_list=["Aurora", "Solid", "Solid Glitter"]),
        b=light(effect="Rainbow", effect_list=["None", "Rainbow"]),
        c=light(effect="colorloop", effect_list=["colorloop", "off"]),
    )
    await room.scene("night")
    assert [c["effect"] for c in hass.calls] == ["Solid", "None", "off"]


async def test_a_light_without_an_effect_only_gets_the_scene():
    room, hass = make(
        a=light(), b=light(effect="None", effect_list=["None", "Rainbow"]), c=light(effect="Odd"),
    )
    await room.scene("night")
    assert all("effect" not in c for c in hass.calls)


# ── Giving the lights back ────────────────────────────────────────────────────

async def test_the_lights_go_back_to_how_they_were(given_back):
    before = light(brightness=80, effect="Aurora", effect_list=["Aurora", "Solid"])
    room, hass = make(a=before, b=light("off"), c=light(brightness=10))
    was_off = hass.table["light.b"]
    await room.scene("night")
    await room.scene("day")
    await room.restore()
    assert before in given_back() and was_off in given_back()
    assert len(given_back()) == 3


async def test_a_light_switched_off_by_hand_stays_off(given_back):
    room, hass = make()
    await room.scene("night")
    hass.table["light.a"] = light("off")
    await room.restore()
    assert len(given_back()) == 2


async def test_lights_are_given_back_once(given_back):
    room, _ = make()
    await room.scene("night")
    await room.restore()
    await room.restore()
    assert len(given_back()) == 3


async def test_a_light_added_during_the_game_is_given_back_too(given_back):
    room, hass = make(["light.a"])
    late = hass.table["light.b"]
    await room.scene("night")
    room.entities = ["light.b"]
    await room.scene("day")
    await room.restore()
    assert late in given_back() and len(given_back()) == 2


async def test_an_unknown_or_unavailable_light_is_left_alone(given_back):
    room, _ = make(["light.a", "light.gone"], a=light("unavailable"))
    await room.scene("night")
    await room.restore()
    assert given_back() == []


# ── The show for each win ─────────────────────────────────────────────────────

@pytest.mark.parametrize("win", ["wolves_win", "village_win", "lovers_win"])
async def test_a_win_keeps_every_light_moving_in_its_own_colours(win, fast_show, given_back):
    room, hass = make()
    room.show(win)
    waits = await fast_show(60)
    await room.restore()

    colors = {tuple(c) for c in LIGHT_SHOWS[win]["colors"]}
    low, high = LIGHT_SHOWS[win]["brightness"]
    assert {tuple(c["rgb_color"]) for c in hass.calls} == colors
    assert all(low <= c["brightness"] <= high for c in hass.calls)
    # Fades only: a quick change would flash.
    assert all(1.5 <= seconds <= 4 for seconds in waits)
    assert all(c["transition"] >= 1.5 for c in hass.calls)


async def test_the_lights_are_not_in_step(fast_show, given_back):
    room, hass = make()
    room.show("wolves_win")
    await fast_show(60)
    await room.restore()
    fades = [[c["transition"] for c in hass.sent_to(e)][:10] for e in LIGHTS]
    levels = [[c["brightness"] for c in hass.sent_to(e)][:10] for e in LIGHTS]
    assert fades[0] != fades[1] != fades[2] and levels[0] != levels[1] != levels[2]


async def test_each_light_breathes_between_dim_and_bright(fast_show, given_back):
    room, hass = make()
    room.show("wolves_win")
    await fast_show(30)
    await room.restore()
    low, high = LIGHT_SHOWS["wolves_win"]["brightness"]
    levels = [c["brightness"] for c in hass.sent_to("light.a")]
    assert all(abs(a - b) >= (high - low) / 3 - 1 for a, b in zip(levels, levels[1:]))


async def test_the_village_win_starts_with_a_different_colour_on_each_light(fast_show, given_back):
    room, hass = make()
    room.show("village_win")
    await fast_show(3)
    await room.restore()
    assert len({tuple(hass.sent_to(e)[0]["rgb_color"]) for e in LIGHTS}) == 3


async def test_nothing_is_sent_once_the_lights_are_given_back(fast_show, given_back):
    room, hass = make()
    room.show("wolves_win")
    await fast_show(9)
    await room.restore()
    sent = len(hass.calls)
    for _ in range(20):
        await asyncio.sleep(0)
    assert len(hass.calls) == sent


async def test_the_show_leaves_a_light_that_was_switched_off(fast_show, given_back):
    room, hass = make()
    room.show("village_win")
    await fast_show(3)
    hass.table["light.a"] = light("off")
    sent = len(hass.sent_to("light.a"))
    await fast_show(40)
    await room.restore()
    assert len(hass.sent_to("light.a")) == sent


def test_every_win_has_a_show_and_scenes_only_hold_what_lights_take():
    assert set(LIGHT_SHOWS) == {"wolves_win", "village_win", "lovers_win"}
    assert len(LIGHT_SHOWS["village_win"]["colors"]) >= 4
    for scene in LIGHT_SCENES.values():
        assert set(scene) == {"rgb_color", "brightness", "transition"}
