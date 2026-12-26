"""Tests for GameEngine lifecycle, event system, and elimination chain."""
import asyncio
import pytest

from loup_garou.game_engine import GameEngine
from loup_garou.const import GameEvent, Phase
from loup_garou.roles.impl.villager import Villager
from loup_garou.roles.impl.werewolf import Werewolf
from loup_garou.roles.impl.seer import Seer
from loup_garou.roles.impl.elder import Elder
from loup_garou.roles.impl.witch import Witch
from loup_garou.roles.impl.cupid import Cupid
from loup_garou.roles.impl.alpha_wolf import AlphaWolf
from loup_garou.roles.impl.minion import Minion
from tests.unit.conftest import answer_turn, make_engine


# ── Setup ─────────────────────────────────────────────────────────────────────

async def test_start_game_emits_game_started():
    engine = make_engine(Villager, Werewolf)
    events = []
    async def capture(d): events.append(d)
    engine.on(GameEvent.GAME_STARTED, capture)
    await engine.start_game(["Alice", "Bob"], ["villager", "werewolf"])
    assert len(events) == 1


async def test_start_game_phase_becomes_role_reveal():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob"], ["villager", "werewolf"])
    assert engine._state.phase == Phase.ROLE_REVEAL


async def test_start_game_mismatched_lengths_raises():
    engine = make_engine(Villager, Werewolf)
    with pytest.raises(ValueError):
        await engine.start_game(["Alice", "Bob"], ["villager"])


async def test_start_game_assigns_sequential_ids():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob"], ["villager", "werewolf"])
    ids = list(engine._state.players.keys())
    assert ids == ["p0", "p1"]


# ── Night flow ────────────────────────────────────────────────────────────────

async def test_begin_night_increments_night_number():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob"], ["villager", "werewolf"])

    async def submit():
        await asyncio.sleep(0)
        await answer_turn(engine, "werewolf", {"target": "p0"})

    asyncio.ensure_future(submit())
    await engine.begin_night()
    assert engine._state.night_number == 1


async def test_begin_night_emits_wake_sleep_events():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob"], ["villager", "werewolf"])
    wake_events = []
    sleep_events = []

    async def on_wake(d): wake_events.append(d)
    async def on_sleep(d): sleep_events.append(d)
    engine.on(GameEvent.NIGHT_ROLE_WAKE, on_wake)
    engine.on(GameEvent.NIGHT_ROLE_SLEEP, on_sleep)

    async def submit():
        await asyncio.sleep(0)
        await answer_turn(engine, "werewolf", {"target": "p0"})

    asyncio.ensure_future(submit())
    await engine.begin_night()

    assert any(e.get("role") == "werewolf" for e in wake_events)
    assert any(e.get("role") == "werewolf" for e in sleep_events)


async def test_wolf_kill_eliminates_player():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob"], ["villager", "werewolf"])
    villager_id = next(p.id for p in engine._state.players.values() if p.role_id == "villager")

    async def submit():
        await asyncio.sleep(0)
        await answer_turn(engine, "werewolf", {"target": villager_id})

    asyncio.ensure_future(submit())
    await engine.begin_night()

    assert not engine._state.players[villager_id].alive


async def test_night_resolved_emitted_after_night():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob"], ["villager", "werewolf"])
    villager_id = next(p.id for p in engine._state.players.values() if p.role_id == "villager")
    events = []
    async def capture(d): events.append(d)
    engine.on(GameEvent.NIGHT_RESOLVED, capture)

    async def submit():
        await asyncio.sleep(0)
        await answer_turn(engine, "werewolf", {"target": villager_id})

    asyncio.ensure_future(submit())
    await engine.begin_night()
    assert len(events) == 1


async def test_wolf_kill_triggers_game_over():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob"], ["villager", "werewolf"])
    villager_id = next(p.id for p in engine._state.players.values() if p.role_id == "villager")

    async def submit():
        await asyncio.sleep(0)
        await answer_turn(engine, "werewolf", {"target": villager_id})

    asyncio.ensure_future(submit())
    await engine.begin_night()
    assert engine._state.phase == Phase.GAME_OVER
    assert engine._state.winner == "wolves"


# ── Vote flow ─────────────────────────────────────────────────────────────────

async def test_vote_eliminates_top_player():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob", "Carol"], ["villager", "villager", "werewolf"])
    alice_id = next(p.id for p in engine._state.players.values() if p.name == "Alice")
    bob_id = next(p.id for p in engine._state.players.values() if p.name == "Bob")
    carol_id = next(p.id for p in engine._state.players.values() if p.name == "Carol")

    await engine.begin_vote()
    eliminated = await engine.resolve_vote({alice_id: bob_id, carol_id: bob_id})
    assert eliminated == bob_id
    assert not engine._state.players[bob_id].alive


async def test_vote_tie_no_elimination():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob", "Carol"], ["villager", "villager", "werewolf"])
    alice_id = next(p.id for p in engine._state.players.values() if p.name == "Alice")
    bob_id = next(p.id for p in engine._state.players.values() if p.name == "Bob")
    carol_id = next(p.id for p in engine._state.players.values() if p.name == "Carol")

    await engine.begin_vote()
    eliminated = await engine.resolve_vote({alice_id: bob_id, carol_id: alice_id})
    assert eliminated is None


async def test_vote_emits_vote_resolved():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(["Alice", "Bob", "Carol"], ["villager", "villager", "werewolf"])
    alice_id = next(p.id for p in engine._state.players.values() if p.name == "Alice")
    bob_id = next(p.id for p in engine._state.players.values() if p.name == "Bob")
    carol_id = next(p.id for p in engine._state.players.values() if p.name == "Carol")

    events = []
    async def capture(d): events.append(d)
    engine.on(GameEvent.VOTE_RESOLVED, capture)

    await engine.begin_vote()
    await engine.resolve_vote({alice_id: carol_id, bob_id: carol_id})
    assert len(events) == 1
    assert events[0]["eliminated"] == carol_id


async def test_day_after_vote_says_it_follows_a_vote():
    engine = make_engine(Villager, Werewolf)
    await engine.start_game(
        ["Alice", "Bob", "Carol", "Dave"], ["villager", "villager", "villager", "werewolf"]
    )
    ids = {p.name: p.id for p in engine._state.players.values()}

    days = []
    async def capture(d): days.append(d)
    engine.on(GameEvent.DAY_STARTED, capture)

    await engine.begin_vote()
    await engine.resolve_vote({ids["Alice"]: ids["Bob"], ids["Carol"]: ids["Bob"]})
    await engine.begin_vote()
    await engine.resolve_vote({ids["Alice"]: ids["Carol"], ids["Carol"]: ids["Alice"]})

    assert days == [
        {"eliminated": [ids["Bob"]], "after": "vote"},
        {"eliminated": [], "after": "vote"},
    ]


# ── Witch integration ─────────────────────────────────────────────────────────

async def test_witch_save_prevents_wolf_kill():
    engine = make_engine(Villager, Werewolf, Witch)
    await engine.start_game(
        ["Alice", "Bob", "Carol"],
        ["villager", "werewolf", "witch"],
    )
    villager_id = next(p.id for p in engine._state.players.values() if p.role_id == "villager")
    witch_id = next(p.id for p in engine._state.players.values() if p.role_id == "witch")

    call_order = []

    async def submit():
        await asyncio.sleep(0)
        call_order.append("wolf")
        await answer_turn(engine, "werewolf", {"target": villager_id})
        await asyncio.sleep(0)
        call_order.append("witch")
        await answer_turn(engine, "witch", {
            "save_target": villager_id,
        })

    asyncio.ensure_future(submit())
    await engine.begin_night()

    assert engine._state.players[villager_id].alive


# ── Elder integration ─────────────────────────────────────────────────────────

async def test_elder_survives_first_wolf_kill_integration():
    engine = make_engine(Villager, Werewolf, Elder)
    await engine.start_game(
        ["Alice", "Bob", "Carol"],
        ["elder", "villager", "werewolf"],
    )
    elder_id = next(p.id for p in engine._state.players.values() if p.role_id == "elder")

    async def submit():
        await asyncio.sleep(0)
        await answer_turn(engine, "werewolf", {"target": elder_id})

    asyncio.ensure_future(submit())
    await engine.begin_night()

    assert engine._state.players[elder_id].alive


# ── Cupid lovers integration ──────────────────────────────────────────────────

async def test_lover_dies_when_partner_eliminated():
    engine = make_engine(Villager, Werewolf, Cupid)
    await engine.start_game(
        ["Alice", "Bob", "Carol", "Dave"],
        ["villager", "villager", "werewolf", "cupid"],
    )
    alice_id = next(p.id for p in engine._state.players.values() if p.name == "Alice")
    bob_id = next(p.id for p in engine._state.players.values() if p.name == "Bob")
    carol_id = next(p.id for p in engine._state.players.values() if p.name == "Carol")

    engine._state.player_links["lovers"] = [alice_id, bob_id]

    async def submit():
        await asyncio.sleep(0)
        await answer_turn(engine, "cupid", {"lovers": []})  # skip night 1 link
        await asyncio.sleep(0)
        await answer_turn(engine, "werewolf", {"target": alice_id})

    asyncio.ensure_future(submit())
    await engine.begin_night()

    assert not engine._state.players[alice_id].alive
    assert not engine._state.players[bob_id].alive


# ── Village win does not depend on the roster ─────────────────────────────────

async def test_village_wins_without_a_villager_role():
    engine = make_engine(Werewolf, Seer, Elder, Witch)
    await engine.start_game(["W", "S", "E", "H"], ["werewolf", "seer", "elder", "witch"])
    await engine.resolve_vote({"p1": "p0", "p2": "p0", "p3": "p0"})
    assert engine._state.phase == Phase.GAME_OVER
    assert engine._state.winner == "village"


async def test_village_wins_when_the_last_wolf_dies_at_night():
    engine = make_engine(Werewolf, Seer, Witch)
    await engine.start_game(["W", "S", "H"], ["werewolf", "seer", "witch"])
    engine._make_ctx().add_pending_kill("p0", "witch_poison")
    await engine._resolve_night()
    assert engine._state.winner == "village"


async def test_alpha_wolf_alone_keeps_the_game_going():
    engine = make_engine(AlphaWolf, Seer, Elder, Witch)
    await engine.start_game(
        ["A", "S", "E", "H", "X"], ["alpha_wolf", "seer", "elder", "witch", "witch"]
    )
    await engine.resolve_vote({"p0": "p4", "p1": "p4"})
    assert engine._state.phase == Phase.DAY
    assert engine._state.winner is None


@pytest.mark.parametrize("dealt", [
    ["alpha_wolf", "werewolf", "villager", "villager", "villager"],  # the werewolf dies first
    ["alpha_wolf", "villager", "villager", "villager", "villager"],  # none was ever dealt
])
async def test_alpha_wolf_alone_takes_the_wolves_turn(dealt):
    engine = make_engine(AlphaWolf, Werewolf, Villager)
    await engine.start_game(["A", "B", "C", "D", "E"], dealt)
    engine._state.players["p1"].alive = False
    woken = []
    async def capture(d): woken.append(d["role"])
    engine.on(GameEvent.NIGHT_ROLE_WAKE, capture)

    night = asyncio.create_task(engine.begin_night())
    await answer_turn(engine, "alpha_wolf", {})
    await answer_turn(engine, "werewolf", {"target": "p2"})
    await night

    assert woken == ["alpha_wolf", "werewolf"]
    assert not engine._state.players["p2"].alive


async def test_the_wolves_turn_is_skipped_once_every_wolf_is_dead():
    engine = make_engine(AlphaWolf, Werewolf, Villager)
    await engine.start_game(["A", "B", "C"], ["alpha_wolf", "werewolf", "villager"])
    engine._state.players["p0"].alive = engine._state.players["p1"].alive = False
    await engine.begin_night()
    assert engine.prompt is None


async def test_minion_alone_does_not_keep_the_game_going():
    engine = make_engine(Werewolf, Minion, Seer, Elder)
    await engine.start_game(["W", "M", "S", "E"], ["werewolf", "minion", "seer", "elder"])
    await engine.resolve_vote({"p2": "p0", "p3": "p0"})
    assert engine._state.winner == "village"


async def test_lovers_win_takes_priority_over_the_village_fallback():
    engine = make_engine(Werewolf, Cupid, Seer)
    await engine.start_game(["W", "C", "S"], ["werewolf", "cupid", "seer"])
    engine._make_ctx().add_link("lovers", ["p1", "p2"])
    await engine.resolve_vote({"p1": "p0", "p2": "p0"})
    assert engine._state.winner == "lovers"
