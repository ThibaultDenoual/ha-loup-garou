"""Unit tests for Atmosphere — TTS modes, phase delays, event handlers."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

# Stub homeassistant before importing anything that pulls it in.
# The test environment does not have the full HA package installed.
# Each sub-module must be a *separate* MagicMock so Python's import
# machinery treats them as distinct modules (not attributes of a parent mock).
for _mod in [
    "homeassistant",
    "homeassistant.core",
    "homeassistant.config_entries",
    "homeassistant.helpers",
    "homeassistant.helpers.entity",
    "homeassistant.components",
    "homeassistant.components.frontend",
    "homeassistant.components.http",
]:
    sys.modules.setdefault(_mod, MagicMock())

import asyncio
from unittest.mock import AsyncMock, patch  # noqa: E402 (after sys.modules setup)

import pytest

from loup_garou.const import GameEvent, TTS_PHASE_DELAYS
from loup_garou.loup_garou.atmosphere import Atmosphere
from loup_garou.narration import NarrationMessage

LOCALES = Path(__file__).parent.parent.parent / "custom_components" / "loup_garou" / "locales"


# ── Fixtures ──────────────────────────────────────────────────────────────────

def make_hass():
    hass = MagicMock()
    hass.services.async_call = AsyncMock()
    return hass


def make_engine_stub():
    engine = MagicMock()
    engine._handlers: dict = {}

    def on(event, handler):
        engine._handlers.setdefault(event, []).append(handler)

    engine.on = on
    engine.get_public_state = MagicMock(return_value={
        "players": [
            {"id": "p0", "name": "Alice", "role_id": "villager", "alive": True},
            {"id": "p1", "name": "Bob",   "role_id": "werewolf", "alive": True},
        ]
    })
    return engine


_LOCALE = {
    "phase.night.start": "La nuit tombe.",
    "phase.day.start_no_death": "Personne n'est mort.",
    "phase.day.start_with_death": "{name} était {article} {role}.",
    "phase.day.prelude_death": "L'aube se lève.",
    "phase.vote.start": "Le vote commence.",
    "phase.vote.tie": "Égalité.",
    "phase.vote.result": "{name} était {article} {role}.",
    "phase.game_over.wolves_win": "Les loups ont gagné.",
    "phase.game_over.village_win": "Le village a gagné.",
    "phase.game_over.lovers_win": "Les amoureux ont gagné.",
    "role.werewolf.wake": "Loups, réveillez-vous.",
    "role.werewolf.sleep": "Loups, dormez.",
    "role.seer.wake": "Voyante, réveillez-vous.",
    "role.seer.sleep": "Voyante, dormez.",
    "role.werewolf.name": "loup-garou",
    "role.villager.name": "villageois",
    "role.seer.name": "voyante",
    "elimination.hunter_shot": "{name} tire sur {target}.",
    "elimination.lover_grief": "{name} meurt de chagrin.",
    "elimination.scapegoat": "{name} est le bouc émissaire.",
    "role.werewolf.article": "un",
    "role.seer.article": "une",
    "role.witch.article": "une",
    "role.little_girl.article": "une",
}

_SLEEP = "loup_garou.loup_garou.atmosphere.asyncio.sleep"


def make_atmosphere(
    *,
    audio_source="tts",
    audio_output="ha",
    speaker="media_player.sonos",
    server=None,
    language="fr",
):
    hass = make_hass()
    engine = make_engine_stub()
    atm = Atmosphere(
        hass=hass,
        engine=engine,
        light_entities=["light.salon"],
        speaker_entity=speaker,
        tts_engine="tts.home_assistant_cloud",
        language=language,
        locale=_LOCALE,
        audio_source=audio_source,
        audio_output=audio_output,
        server=server,
    )
    return atm, hass, engine


# ═══════════════════════════════════════════════════════════════════════════════
# TTS_PHASE_DELAYS completeness
# ═══════════════════════════════════════════════════════════════════════════════

def test_tts_phase_delays_has_all_keys():
    expected = {
        "night_start", "role_wake", "role_sleep",
        "day_no_death", "day_prelude", "day_with_death", "day_debate",
        "vote_start", "vote_result",
        "elimination_live", "game_over", "game_over_reveal", "intro",
    }
    assert set(TTS_PHASE_DELAYS.keys()) == expected


def test_tts_phase_delays_are_positive_floats():
    for key, value in TTS_PHASE_DELAYS.items():
        assert isinstance(value, float), f"{key} is not a float"
        assert value > 0, f"{key} must be > 0"


# ═══════════════════════════════════════════════════════════════════════════════
# speak() — HA mode
# ═══════════════════════════════════════════════════════════════════════════════

async def test_speak_ha_mode_calls_tts_service():
    atm, hass, _ = make_atmosphere(audio_output="ha")
    with patch("loup_garou.loup_garou.atmosphere.asyncio.sleep", new_callable=AsyncMock):
        await atm.speak(NarrationMessage(text="Bonjour", lang="fr", delay_key="role_wake"))
    hass.services.async_call.assert_awaited_once()
    call_args = hass.services.async_call.call_args[0]
    assert call_args[0] == "tts"
    assert call_args[1] == "speak"
    assert call_args[2]["message"] == "Bonjour"


async def test_speak_ha_mode_sleeps_for_delay_key():
    atm, _, _ = make_atmosphere(audio_output="ha")
    sleep_calls = []
    async def fake_sleep(seconds):
        sleep_calls.append(seconds)
    with patch("loup_garou.loup_garou.atmosphere.asyncio.sleep", fake_sleep):
        await atm.speak(NarrationMessage(text="Hello", lang="fr", delay_key="night_start"))
    assert sleep_calls == [TTS_PHASE_DELAYS["night_start"]]


async def test_speak_ha_mode_unknown_delay_key_uses_default():
    atm, _, _ = make_atmosphere(audio_output="ha")
    sleep_calls = []
    async def fake_sleep(seconds):
        sleep_calls.append(seconds)
    with patch("loup_garou.loup_garou.atmosphere.asyncio.sleep", fake_sleep):
        await atm.speak(NarrationMessage(text="Hello", lang="fr", delay_key="nonexistent_key"))
    assert sleep_calls == [2.5]


async def test_speak_ha_mode_each_delay_key_uses_correct_duration():
    for key, expected_delay in TTS_PHASE_DELAYS.items():
        atm, _, _ = make_atmosphere(audio_output="ha")
        sleep_calls = []
        async def fake_sleep(s, _key=key):
            sleep_calls.append(s)
        with patch("loup_garou.loup_garou.atmosphere.asyncio.sleep", fake_sleep):
            await atm.speak(NarrationMessage(text="x", lang="fr", delay_key=key))
        assert sleep_calls == [expected_delay], f"Wrong delay for key={key!r}"


async def test_speak_ha_mode_empty_text_skips():
    atm, hass, _ = make_atmosphere(audio_output="ha")
    await atm.speak(NarrationMessage(text="", lang="fr", delay_key="role_wake"))
    hass.services.async_call.assert_not_awaited()


async def test_speak_ha_mode_no_speaker_skips():
    atm, hass, _ = make_atmosphere(audio_output="ha", speaker="")
    await atm.speak(NarrationMessage(text="Hello", lang="fr", delay_key="role_wake"))
    hass.services.async_call.assert_not_awaited()


async def test_speak_ha_mode_service_error_does_not_raise():
    atm, hass, _ = make_atmosphere(audio_output="ha")
    hass.services.async_call = AsyncMock(side_effect=Exception("TTS broken"))
    with patch("loup_garou.loup_garou.atmosphere.asyncio.sleep", new_callable=AsyncMock):
        await atm.speak(NarrationMessage(text="Broken", lang="fr", delay_key="role_wake"))


async def test_speak_ha_mode_passes_language_to_service():
    atm, hass, _ = make_atmosphere(audio_output="ha", language="en")
    with patch("loup_garou.loup_garou.atmosphere.asyncio.sleep", new_callable=AsyncMock):
        await atm.speak(NarrationMessage(text="Good night", lang="en", delay_key="night_start"))
    call_data = hass.services.async_call.call_args[0][2]
    assert call_data["language"] == "en"


# ═══════════════════════════════════════════════════════════════════════════════
# speak() — browser mode
# ═══════════════════════════════════════════════════════════════════════════════

async def test_speak_browser_mode_calls_server_narrate():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, hass, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    await atm.speak(NarrationMessage(text="Good night", lang="fr", delay_key="night_start"))
    server.narrate.assert_awaited_once()
    msg = server.narrate.call_args[0][0]
    assert isinstance(msg, NarrationMessage)
    assert msg.text == "Good night"
    assert msg.lang == "fr"
    assert msg.audio_url is None
    hass.services.async_call.assert_not_awaited()


async def test_speak_browser_mode_no_server_is_silent():
    atm, hass, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=None)
    await atm.speak(NarrationMessage(text="Good night", lang="fr", delay_key="night_start"))
    hass.services.async_call.assert_not_awaited()


async def test_speak_browser_mode_empty_text_skips_narrate():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    await atm.speak(NarrationMessage(text="", lang="fr", delay_key="role_wake"))
    server.narrate.assert_not_awaited()


async def test_speak_browser_mode_does_not_sleep():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    sleep_calls = []
    async def fake_sleep(s):
        sleep_calls.append(s)
    with patch("loup_garou.loup_garou.atmosphere.asyncio.sleep", fake_sleep):
        await atm.speak(NarrationMessage(text="Hello", lang="fr", delay_key="night_start"))
    assert sleep_calls == []


async def test_speak_browser_mode_passes_language():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server, language="en")
    await atm.speak(NarrationMessage(text="Good night", lang="en", delay_key="night_start"))
    server.narrate.assert_awaited_once()
    msg = server.narrate.call_args[0][0]
    assert msg.lang == "en"


# ═══════════════════════════════════════════════════════════════════════════════
# Locale helpers
# ═══════════════════════════════════════════════════════════════════════════════

def test_t_returns_locale_string():
    atm, _, _ = make_atmosphere()
    assert atm.t("phase.night.start") == "La nuit tombe."


def test_t_returns_empty_for_missing_key():
    atm, _, _ = make_atmosphere()
    assert atm.t("this.key.does.not.exist") == ""


def test_t_substitutes_template_variables():
    atm, _, _ = make_atmosphere()
    result = atm.t("phase.day.start_with_death", name="Alice", article="un", role="villageois")
    assert "Alice" in result
    assert "villageois" in result


def test_article_masculine_for_werewolf():
    atm, _, _ = make_atmosphere(language="fr")
    assert atm._article("werewolf") == "un"


def test_article_feminine_for_seer():
    atm, _, _ = make_atmosphere(language="fr")
    assert atm._article("seer") == "une"


def test_english_says_an_elder_and_an_alpha_wolf():
    atm, _, _ = make_atmosphere(language="en")
    atm._locale = json.loads((LOCALES / "en.json").read_text())
    assert [atm._article(r) for r in ("elder", "alpha_wolf", "seer")] == ["an", "an", "a"]


def test_article_feminine_for_witch():
    atm, _, _ = make_atmosphere(language="fr")
    assert atm._article("witch") == "une"


def test_article_feminine_for_little_girl():
    atm, _, _ = make_atmosphere(language="fr")
    assert atm._article("little_girl") == "une"


# ═══════════════════════════════════════════════════════════════════════════════
# wire_events registers handlers
# ═══════════════════════════════════════════════════════════════════════════════

def test_wire_events_registers_all_expected_events():
    atm, _, engine = make_atmosphere()
    atm.wire_events()
    registered = set(engine._handlers.keys())
    assert GameEvent.GAME_STARTED in registered
    assert GameEvent.PHASE_CHANGED in registered
    assert GameEvent.NIGHT_ROLE_WAKE in registered
    assert GameEvent.NIGHT_ROLE_SLEEP in registered
    assert GameEvent.DAY_STARTED in registered
    assert GameEvent.VOTE_STARTED in registered
    assert GameEvent.VOTE_RESOLVED in registered
    assert GameEvent.PLAYER_ELIMINATED in registered
    assert GameEvent.GAME_OVER in registered


# ═══════════════════════════════════════════════════════════════════════════════
# Event handlers — speak() called with correct delay_key
# ═══════════════════════════════════════════════════════════════════════════════

async def test_on_phase_changed_night_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_phase_changed({"phase": "night"})
    server.narrate.assert_awaited_once()


async def test_on_phase_changed_day_phase_skips_tts():
    """Day phase is handled by the dedicated day_started event, not phase_changed."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    await atm._on_phase_changed({"phase": "day"})
    server.narrate.assert_not_awaited()


async def test_on_role_wake_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_role_wake({"role": "werewolf"})
    server.narrate.assert_awaited_once()


async def test_on_role_wake_with_result_skips_tts():
    """Seer investigation result is read on-screen; no narration."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    await atm._on_role_wake({"role": "seer", "result": {"player_id": "p1", "role_id": "werewolf"}})
    server.narrate.assert_not_awaited()


async def test_on_role_sleep_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_role_sleep({"role": "werewolf"})
    server.narrate.assert_awaited_once()


async def test_on_day_started_no_deaths_narrates_once():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_day_started({"eliminated": []})
    assert server.narrate.await_count == 1


async def test_on_day_started_with_death_narrates_prelude_then_per_victim():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, engine = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    engine.get_public_state.return_value = {
        "players": [
            {"id": "p0", "name": "Alice", "role_id": "villager", "alive": False},
            {"id": "p1", "name": "Bob",   "role_id": "villager", "alive": False},
            {"id": "p2", "name": "Carol", "role_id": "werewolf", "alive": True},
        ]
    }
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_day_started({"eliminated": ["p0", "p1"]})
    # 1 prelude + 2 per-victim = 3 total
    assert server.narrate.await_count == 3


async def test_a_death_told_during_the_night_is_not_told_again_at_dawn():
    """The Hunter's target and a grieving lover have had their line already."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, engine = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    names = ["Hunter", "Target", "Lover"]
    engine.get_public_state.return_value = {"players": [
        {"id": f"p{i}", "name": name, "role_id": "villager", "alive": False}
        for i, name in enumerate(names)
    ]}

    def told():
        lines = [call.args[0].text for call in server.narrate.await_args_list]
        return {name: sum(name in line for line in lines) for name in names}

    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_phase_changed({"phase": "night"})
        await atm._on_hunter_shot({
            "hunter_id": "p0", "hunter_name": "Hunter", "target_id": "p1", "target_name": "Target",
        })
        await atm._on_player_eliminated({"player_id": "p2", "cause": "lover_grief", "name": "Lover"})
        server.narrate.reset_mock()
        await atm._on_day_started({"eliminated": ["p0", "p1", "p2"]})
        assert told() == {"Hunter": 1, "Target": 0, "Lover": 0}

        # The next night starts afresh: a new game has the same player ids.
        await atm._on_phase_changed({"phase": "night"})
        server.narrate.reset_mock()
        await atm._on_day_started({"eliminated": ["p1"]})
        assert told() == {"Hunter": 0, "Target": 1, "Lover": 0}


async def test_on_day_started_after_night_sets_day_lights():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock) as lights:
        with patch(_SLEEP, new_callable=AsyncMock):
            await atm._on_day_started({"eliminated": [], "after": "night"})
        await asyncio.sleep(0)  # the lights run as a task
    lights.assert_awaited_once_with("day")


@pytest.mark.parametrize("eliminated", [[], ["p0"]])
async def test_on_day_started_after_vote_keeps_lights_and_stays_silent(eliminated):
    """#47: the day the engine starts after a vote is not a new dawn."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    atm._current_scene = "death"
    with patch.object(atm, "_set_lights", new_callable=AsyncMock) as lights:
        with patch(_SLEEP, new_callable=AsyncMock):
            await atm._on_day_started({"eliminated": eliminated, "after": "vote"})
        await asyncio.sleep(0)
    lights.assert_not_awaited()
    server.narrate.assert_not_awaited()
    assert atm._current_scene == "death"


async def test_on_vote_started_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    await atm._on_vote_started({})
    server.narrate.assert_awaited_once()


async def test_on_vote_resolved_tie_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_vote_resolved({"eliminated": None, "tie": True})
    server.narrate.assert_awaited_once()


async def test_the_scapegoat_of_a_tie_is_announced_once():
    """The village voted nobody out: only the scapegoat line tells the death."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, engine = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    goat = {"id": "p0", "name": "Alice", "role_id": "scapegoat", "alive": True}
    engine.get_public_state.return_value = {"players": [goat]}
    with patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_vote_resolved({"eliminated": "p0", "tie": True})
        server.narrate.assert_not_awaited()
        await atm._on_player_eliminated(
            {"player_id": "p0", "name": "Alice", "role": "scapegoat", "cause": "scapegoat"})
    server.narrate.assert_awaited_once()


async def test_on_vote_resolved_with_elimination_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, engine = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    engine.get_public_state.return_value = {
        "players": [
            {"id": "p0", "name": "Alice", "role_id": "werewolf", "alive": False},
        ]
    }
    with patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_vote_resolved({"eliminated": "p0", "tie": False})
    server.narrate.assert_awaited_once()


async def test_on_game_over_wolves_win_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_game_over({"winner": "wolves"})
        await atm.shutdown()
    server.narrate.assert_awaited_once()


async def test_on_game_over_village_win_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_game_over({"winner": "village"})
        await atm.shutdown()
    server.narrate.assert_awaited_once()


async def test_on_hunter_shot_narrates_with_both_names():
    """HUNTER_SHOT event (not PLAYER_ELIMINATED) triggers TTS with hunter + target names (fixes #8)."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_hunter_shot({
            "hunter_name": "Alice",
            "target_name": "Bob",
            "hunter_id": "p0",
            "target_id": "p1",
            "target_role": "villager",
        })
    server.narrate.assert_awaited_once()
    msg = server.narrate.call_args[0][0]
    assert "Alice" in msg.text
    assert "Bob" in msg.text


async def test_on_player_eliminated_hunter_cause_is_silent():
    """PLAYER_ELIMINATED with hunter-related cause should NOT trigger duplicate TTS (handled by HUNTER_SHOT event)."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    # The target's PLAYER_ELIMINATED fires with the original cause (e.g. village_vote),
    # not "hunter_shot", so no special handling is needed here.
    await atm._on_player_eliminated({"cause": "village_vote", "name": "Bob", "role": "villager"})
    server.narrate.assert_not_awaited()


async def test_on_player_eliminated_lover_grief_narrates():
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock), \
         patch(_SLEEP, new_callable=AsyncMock):
        await atm._on_player_eliminated({"cause": "lover_grief", "name": "Bob"})
    server.narrate.assert_awaited_once()


@pytest.mark.parametrize("handler, data", [
    ("_on_hunter_shot", {"hunter_name": "Alice", "target_name": "Bob"}),
    ("_on_player_eliminated", {"cause": "lover_grief", "name": "Bob"}),
    ("_on_player_eliminated", {"cause": "scapegoat", "name": "Bob", "role": "scapegoat"}),
])
async def test_a_live_death_holds_the_death_scene_before_moving_on(handler, data):
    """#79: the death sinks in before the game goes on, game over included."""
    from loup_garou.const import DEATH_BEAT

    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    with patch.object(atm, "_set_lights", new_callable=AsyncMock) as lights:
        with patch(_SLEEP, new_callable=AsyncMock) as sleep:
            await getattr(atm, handler)(data)
        await asyncio.sleep(0)  # the lights run as a task
    lights.assert_awaited_once_with("death")
    server.narrate.assert_awaited_once()
    assert sleep.await_args_list[-1].args == (DEATH_BEAT,)


async def test_the_hunter_wakes_to_a_recorded_line_and_the_death_scene():
    """#79: the Hunter's choice is announced, in red."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="static", audio_output="browser", server=server)
    atm._locale["role.hunter.wake"] = "Hunter… you are hit."
    with patch.object(atm, "_set_lights", new_callable=AsyncMock) as lights:
        with patch(_SLEEP, new_callable=AsyncMock):
            await atm._on_role_wake({"role": "hunter", "player_id": "p0"})
        await asyncio.sleep(0)
    lights.assert_awaited_once_with("death")
    msg = server.narrate.await_args.args[0]
    assert msg.audio_url.endswith("/role_hunter_wake.mp3")
    assert msg.audio_seconds


async def test_on_player_eliminated_wolf_kill_is_silent():
    """Wolf kills are announced at day start, not immediately."""
    server = MagicMock()
    server.narrate = AsyncMock()
    atm, _, _ = make_atmosphere(audio_source="tts", audio_output="browser", server=server)
    await atm._on_player_eliminated({"cause": "wolf_kill", "name": "Alice"})
    server.narrate.assert_not_awaited()


# ═══════════════════════════════════════════════════════════════════════════════
# _set_lights — HA service calls
# ═══════════════════════════════════════════════════════════════════════════════

async def test_set_lights_calls_ha_service_for_each_light():
    atm, hass, _ = make_atmosphere()
    atm._room.entities = ["light.a", "light.b"]
    await atm._set_lights("night")
    assert hass.services.async_call.await_count == 2


async def test_set_lights_unknown_scene_is_noop():
    atm, hass, _ = make_atmosphere()
    await atm._set_lights("this_scene_does_not_exist")
    hass.services.async_call.assert_not_awaited()


async def test_set_lights_no_lights_configured_is_noop():
    atm, hass, _ = make_atmosphere()
    atm._room.entities = []
    await atm._set_lights("night")
    hass.services.async_call.assert_not_awaited()


async def test_set_lights_service_error_does_not_raise():
    atm, hass, _ = make_atmosphere()
    hass.services.async_call = AsyncMock(side_effect=Exception("light broken"))
    await atm._set_lights("night")


# ═══════════════════════════════════════════════════════════════════════════════
# The room's lights around a game
# ═══════════════════════════════════════════════════════════════════════════════

def watch_room(atm):
    """Replace the room with one that notes what it is asked, and when."""
    steps: list = []
    atm._room = MagicMock()
    atm._room.scene = AsyncMock(side_effect=lambda key: steps.append(key))
    atm._room.show = MagicMock(side_effect=lambda key: steps.append(f"show {key}"))
    atm._room.restore = AsyncMock(side_effect=lambda: steps.append("restore"))

    async def speak(msg):
        steps.append("line")

    atm.speak = speak
    return steps


async def test_a_win_plays_its_show_then_gives_the_lights_back():
    from loup_garou.const import LIGHTS_BACK_AFTER

    atm, _, _ = make_atmosphere()
    steps = watch_room(atm)
    with patch(_SLEEP, new_callable=AsyncMock) as sleep:
        await atm._on_game_over({"winner": "wolves"})
        # The new-game prompt doesn't wait for the lights.
        assert steps == ["show wolves_win", "line", "line"]
        await atm._ending
    assert steps[-1] == "restore"
    assert sleep.await_args.args == (LIGHTS_BACK_AFTER,)


async def test_the_end_of_a_demo_does_not_cut_the_show():
    atm, _, _ = make_atmosphere()
    steps = watch_room(atm)
    held = asyncio.Event()
    atm._ending = asyncio.create_task(held.wait())
    await atm._on_phase_changed({"phase": "setup"})
    assert "restore" not in steps
    held.set()
    await atm._ending


async def test_quitting_gives_the_lights_back_at_once():
    atm, _, _ = make_atmosphere()
    steps = watch_room(atm)
    await atm._on_phase_changed({"phase": "setup"})
    await atm._ending
    assert steps == ["restore"]


async def test_the_first_night_waits_for_the_intro():
    atm, _, _ = make_atmosphere()
    steps = watch_room(atm)
    said = asyncio.Event()

    async def intro():
        await said.wait()
        steps.append("intro over")

    atm._intro_task = asyncio.create_task(intro())
    night = asyncio.create_task(atm._on_phase_changed({"phase": "night"}))
    await asyncio.sleep(0.01)
    assert steps == []
    said.set()
    await night
    assert steps == ["intro over", "night", "line"]


async def test_quitting_stops_the_intro():
    atm, _, _ = make_atmosphere()
    watch_room(atm)
    intro = atm._intro_task = asyncio.create_task(asyncio.Event().wait())
    await atm._on_phase_changed({"phase": "setup"})
    await atm._ending
    assert intro.cancelled()


async def test_unloading_gives_the_lights_back():
    atm, _, _ = make_atmosphere()
    steps = watch_room(atm)
    atm._intro_task = asyncio.create_task(asyncio.Event().wait())
    await atm.shutdown()
    assert steps == ["restore"]
    assert atm._intro_task.cancelled()


async def test_a_new_game_cuts_the_last_ones_show():
    atm, _, _ = make_atmosphere()
    steps = watch_room(atm)
    show = atm._ending = asyncio.create_task(asyncio.Event().wait())
    await atm._on_game_started({})
    await atm._ending
    await atm._intro_task
    assert show.cancelled()
    assert steps == ["restore", "line"]
