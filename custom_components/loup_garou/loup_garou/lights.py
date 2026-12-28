"""The room's lights: a look for each moment, a show for each win, then back to normal."""
from __future__ import annotations

import asyncio
import logging
import random
from asyncio import sleep

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.state import async_reproduce_state

from ..const import LIGHT_SCENES, LIGHT_SHOWS, LIGHTS_BACK_FADE, LIGHTS_OFF_LOOK, SHOW_FADE

_LOGGER = logging.getLogger(__name__)

# What lights call "no effect": WLED, ESPHome, and most others.
_NO_EFFECT = {"solid", "none", "off"}


class RoomLights:
    def __init__(
        self, hass: HomeAssistant, entities: list[str], rng: random.Random | None = None
    ) -> None:
        self._hass = hass
        self.entities = entities
        self._rng = rng or random.Random()
        # Each light as the game found it; None if it had nothing to go back to.
        self._before: dict[str, State | None] = {}
        self._show: list[asyncio.Task] = []
        self._giving_back: asyncio.Future | None = None

    async def scene(self, key: str) -> None:
        """Give every light the same look, held until the next one."""
        look = LIGHT_SCENES.get(key)
        if not look:
            return
        self._stop_show()
        # Or the last game's fade would be remembered as the room's own look.
        await self._until_given_back()
        self._remember()
        for entity_id in self.entities:
            await self._send(entity_id, look)

    def show(self, key: str) -> None:
        """Start a win's show: every light fades on its own until restore()."""
        look = LIGHT_SHOWS.get(key)
        if not look:
            return
        self._stop_show()
        self._remember()
        colors = self._rng.sample(look["colors"], len(look["colors"]))
        self._show = [
            asyncio.create_task(self._drift(entity_id, look, colors[i % len(colors)]))
            for i, entity_id in enumerate(self.entities)
        ]

    async def restore(self) -> None:
        """Give the lights back as the game found them.

        A light that is off by now was switched off by someone, as the game
        never does it: it stays off.
        """
        self._stop_show()
        await self._until_given_back()
        before, self._before = self._before, {}
        states = [
            state for entity_id, state in before.items()
            if state and not self._is_off(entity_id)
        ]
        if not states:
            return
        _LOGGER.debug("Giving %d lights back", len(states))
        self._giving_back = asyncio.ensure_future(self._give_back(states))
        await self._until_given_back()

    # ── Internals ─────────────────────────────────────────────────────────────

    async def _give_back(self, states: list[State]) -> None:
        were_off = [state for state in states if state.state == "off"]
        for state in were_off:
            await self._send(state.entity_id, LIGHTS_OFF_LOOK)
        await self._reproduce([state for state in states if state.state == "on"])
        if were_off:
            await sleep(LIGHTS_OFF_LOOK["transition"])
            await self._reproduce(were_off)

    async def _reproduce(self, states: list[State]) -> None:
        if not states:
            return
        try:
            await async_reproduce_state(
                self._hass, states, reproduce_options={"transition": LIGHTS_BACK_FADE},
            )
        except Exception:
            _LOGGER.exception("Failed to give the lights back")

    async def _until_given_back(self) -> None:
        # Shielded: a new game or an unload must not leave half of them behind.
        if self._giving_back and not self._giving_back.done():
            await asyncio.shield(self._giving_back)

    def _remember(self) -> None:
        # All of them before the first command: a group changes its members too.
        for entity_id in self.entities:
            if entity_id not in self._before:
                state = self._hass.states.get(entity_id)
                usable = getattr(state, "state", None) in ("on", "off")
                self._before[entity_id] = state if usable else None

    def _stop_show(self) -> None:
        for task in self._show:
            task.cancel()
        self._show = []

    async def _drift(self, entity_id: str, look: dict, color: tuple) -> None:
        """Fade one light between dim and bright, at its own random pace."""
        low, high = look["brightness"]
        third = (high - low) / 3
        bright = self._rng.random() < 0.5
        while True:
            swing = self._rng.uniform(0, third)
            seconds = self._rng.uniform(*SHOW_FADE)
            await self._send(entity_id, {
                "rgb_color": color,
                "brightness": round(high - swing if bright else low + swing),
                "transition": round(seconds, 1),
            })
            await sleep(seconds)
            if self._is_off(entity_id):
                return
            bright = not bright
            color = self._rng.choice([c for c in look["colors"] if c != color] or [color])

    def _is_off(self, entity_id: str) -> bool:
        return getattr(self._hass.states.get(entity_id), "state", None) == "off"

    async def _send(self, entity_id: str, look: dict) -> None:
        data = {"entity_id": entity_id, **look}
        # A running effect would hide the colour.
        effect = self._effect_to_stop_with(entity_id)
        if effect:
            data["effect"] = effect
        try:
            await self._hass.services.async_call("light", "turn_on", data, blocking=False)
        except Exception:
            _LOGGER.exception("Failed to set %s", entity_id)

    def _effect_to_stop_with(self, entity_id: str) -> str | None:
        """The light's own name for "no effect", if it is or may be running one.

        A light that is off comes on with its last effect, which Home Assistant
        doesn't tell while it is off.
        """
        attributes = getattr(self._hass.states.get(entity_id), "attributes", {})
        running = attributes.get("effect")
        if not self._is_off(entity_id) and (not running or running.lower() in _NO_EFFECT):
            return None
        names = attributes.get("effect_list") or []
        return next((name for name in names if name.lower() in _NO_EFFECT), None)
