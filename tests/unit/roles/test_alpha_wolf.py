"""Tests for Alpha Wolf role."""
import asyncio

import pytest

from loup_garou.game_engine import GameEngine
from loup_garou.roles.impl.villager import Villager
from loup_garou.roles.impl.werewolf import Werewolf
from loup_garou.roles.impl.alpha_wolf import AlphaWolf
from loup_garou.roles.impl.cupid import Cupid
from loup_garou.roles.impl.sheriff import Sheriff
from tests.unit.conftest import answer_turn, make_engine, make_ctx


async def test_alpha_wolf_has_night_action():
    assert AlphaWolf.has_night_action is True


async def test_alpha_wolf_flag_set_on_game_start():
    engine = make_engine(Villager, Werewolf, AlphaWolf)
    await engine.start_game(["Alice", "Bob", "Carol"], ["villager", "werewolf", "alpha_wolf"])
    state = engine._state
    alpha_id = next(p.id for p in state.players.values() if p.role_id == "alpha_wolf")
    assert state.player_flags[alpha_id]["alpha_conversion_used"] is False


async def test_alpha_wolf_converts_villager():
    engine = make_engine(Villager, Werewolf, AlphaWolf)
    await engine.start_game(["Alice", "Bob", "Carol"], ["villager", "werewolf", "alpha_wolf"])
    state = engine._state
    alpha_id = next(p.id for p in state.players.values() if p.role_id == "alpha_wolf")
    villager_id = next(p.id for p in state.players.values() if p.role_id == "villager")

    ctx = make_ctx(state)
    role = engine._roles["alpha_wolf"]
    await role.on_night_action(ctx, {"player_id": alpha_id, "convert_target": villager_id})

    assert state.players[villager_id].role_id == "werewolf"
    assert state.player_flags[alpha_id]["alpha_conversion_used"] is True


async def test_alpha_wolf_cannot_convert_twice():
    engine = make_engine(Villager, Werewolf, AlphaWolf)
    await engine.start_game(
        ["Alice", "Bob", "Carol", "Dave"],
        ["villager", "villager", "werewolf", "alpha_wolf"],
    )
    state = engine._state
    alpha_id = next(p.id for p in state.players.values() if p.role_id == "alpha_wolf")
    villagers = [p.id for p in state.players.values() if p.role_id == "villager"]
    state.player_flags[alpha_id]["alpha_conversion_used"] = True

    ctx = make_ctx(state)
    role = engine._roles["alpha_wolf"]
    await role.on_night_action(ctx, {"player_id": alpha_id, "convert_target": villagers[0]})

    assert state.players[villagers[0]].role_id == "villager"


async def test_alpha_wolf_cannot_convert_another_wolf():
    engine = make_engine(Villager, Werewolf, AlphaWolf)
    await engine.start_game(["Alice", "Bob", "Carol"], ["villager", "werewolf", "alpha_wolf"])
    state = engine._state
    alpha_id = next(p.id for p in state.players.values() if p.role_id == "alpha_wolf")
    wolf_id = next(p.id for p in state.players.values() if p.role_id == "werewolf")

    ctx = make_ctx(state)
    role = engine._roles["alpha_wolf"]
    await role.on_night_action(ctx, {"player_id": alpha_id, "convert_target": wolf_id})

    assert state.players[wolf_id].role_id == "werewolf"
    assert not state.player_flags[alpha_id]["alpha_conversion_used"]


async def test_alpha_wolf_converts_without_player_id_in_payload():
    """Frontend never sends player_id; wolf_id must be resolved from ctx."""
    engine = make_engine(Villager, Werewolf, AlphaWolf)
    await engine.start_game(
        ["Alice", "Bob", "Carol", "Dave"],
        ["villager", "villager", "werewolf", "alpha_wolf"],
    )
    state = engine._state
    alpha_id = next(p.id for p in state.players.values() if p.role_id == "alpha_wolf")
    villager_id = next(p.id for p in state.players.values() if p.role_id == "villager")

    ctx = make_ctx(state)
    role = engine._roles["alpha_wolf"]
    # No player_id in payload — matches what the real frontend sends
    await role.on_night_action(ctx, {"convert_target": villager_id})

    assert state.players[villager_id].role_id == "werewolf"
    assert state.player_flags[alpha_id]["alpha_conversion_used"] is True


async def test_alpha_wolf_only_converts_once_without_player_id():
    """Conversion flag must block a second convert even when player_id is absent."""
    engine = make_engine(Villager, Werewolf, AlphaWolf)
    await engine.start_game(
        ["Alice", "Bob", "Carol", "Dave"],
        ["villager", "villager", "werewolf", "alpha_wolf"],
    )
    state = engine._state
    alpha_id = next(p.id for p in state.players.values() if p.role_id == "alpha_wolf")
    villagers = [p.id for p in state.players.values() if p.role_id == "villager"]

    ctx = make_ctx(state)
    role = engine._roles["alpha_wolf"]
    await role.on_night_action(ctx, {"convert_target": villagers[0]})
    await role.on_night_action(ctx, {"convert_target": villagers[1]})

    # Only the first target should have been converted
    assert state.players[villagers[0]].role_id == "werewolf"
    assert state.players[villagers[1]].role_id == "villager"
    assert state.player_flags[alpha_id]["alpha_conversion_used"] is True


async def test_alpha_wolf_check_win():
    engine = make_engine(Villager, AlphaWolf)
    await engine.start_game(["Alice", "Bob"], ["villager", "alpha_wolf"])
    state = engine._state
    villager_id = next(p.id for p in state.players.values() if p.role_id == "villager")
    state.players[villager_id].alive = False

    ctx = make_ctx(state)
    role = engine._roles["alpha_wolf"]
    result = await role.check_win(ctx)
    assert result == "wolves"


# ── A bitten player's old role stays in play ──────────────────────────────────

async def test_the_lovers_still_die_together_once_cupid_is_a_wolf():
    engine = make_engine(AlphaWolf, Werewolf, Cupid, Villager)
    await engine.start_game(
        ["A", "C", "L1", "L2", "X", "Y"],
        ["alpha_wolf", "cupid", "villager", "villager", "villager", "villager"],
    )
    ctx = engine._make_ctx()
    ctx.add_link("lovers", ["p2", "p3"])
    await engine._roles["alpha_wolf"].on_night_action(ctx, {"convert_target": "p1"})

    await engine.resolve_vote({"p4": "p2", "p5": "p2"})

    assert not engine._state.players["p2"].alive
    assert not engine._state.players["p3"].alive


async def test_the_village_still_elects_a_sheriff_once_the_sheriff_card_is_a_wolf():
    engine = make_engine(AlphaWolf, Werewolf, Sheriff, Villager)
    await engine.start_game(["A", "S", "X", "Y"], ["alpha_wolf", "sheriff", "villager", "villager"])
    await engine._roles["alpha_wolf"].on_night_action(engine._make_ctx(), {"convert_target": "p1"})

    day = asyncio.create_task(engine._play_day())
    await answer_turn(engine, "sheriff", {"target": "p2"})
    await answer_turn(engine, None, {"next": "night"})
    await day
    assert engine._make_ctx().get_flag("p2", "sheriff")
