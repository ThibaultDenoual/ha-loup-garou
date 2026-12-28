"""E2E tests for browser TTS narrate/tts_done protocol over WebSocket."""
from __future__ import annotations

import asyncio

import aiohttp
import pytest
from aiohttp.test_utils import TestServer
from aiohttp import web

from loup_garou import game_server
from loup_garou.game_engine import GameEngine
from loup_garou.game_server import LoupGarouServer
from loup_garou.const import CONF_AUDIO_SOURCE, CONF_AUDIO_OUTPUT
from loup_garou.narration import NarrationMessage
from loup_garou.roles.impl.villager import Villager
from loup_garou.roles.impl.werewolf import Werewolf
from loup_garou.roles.impl.seer import Seer
from tests.e2e.conftest import answer, wait_prompt, drain, make_app


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_tts_server(audio_source="tts", audio_output="browser"):
    roles = {cls.id: cls() for cls in (Villager, Werewolf, Seer)}
    engine = GameEngine(roles=roles)
    server = LoupGarouServer(engine, config={
        CONF_AUDIO_SOURCE: audio_source,
        CONF_AUDIO_OUTPUT: audio_output,
    })
    server.wire_events()
    return engine, server


async def ws_connect(test_server, session):
    return await session.ws_connect(test_server.make_url("/ws"))


# ═══════════════════════════════════════════════════════════════════════════════
# narrate message structure + tts_done round-trip
# ═══════════════════════════════════════════════════════════════════════════════

async def test_tts_done_unblocks_narrate():
    """Client sending tts_done releases the narrate() future."""
    engine, srv = make_tts_server()
    app = make_app(srv)
    async with TestServer(app) as ts:
        async with aiohttp.ClientSession() as session:
            async with await ws_connect(ts, session) as ws:
                narrate_completed = asyncio.Event()

                async def _run_narrate():
                    await srv.narrate(NarrationMessage("Good night", "fr"))
                    narrate_completed.set()

                narrate_task = asyncio.create_task(_run_narrate())

                # Wait for narrate broadcast — verify both text and lang are sent
                msgs = await drain(ws, until_type="narrate", timeout=2.0)
                assert msgs[-1]["data"]["text"] == "Good night"
                assert msgs[-1]["data"]["lang"] == "fr"

                # Send tts_done
                await ws.send_json({"cmd": "tts_done", "data": {}})

                # narrate() should unblock quickly
                await asyncio.wait_for(narrate_completed.wait(), timeout=2.0)
                assert narrate_completed.is_set()
                await narrate_task  # clean up the task before teardown


async def test_a_new_line_takes_over_from_the_one_in_progress():
    """The phone drops the old line without a tts_done, so the server must let it go
    at once, and the old line must not take the new one's tts_done with it."""
    engine, srv = make_tts_server()
    async with TestServer(make_app(srv)) as ts, aiohttp.ClientSession() as session:
        async with await ws_connect(ts, session) as ws:
            intro = asyncio.create_task(srv.narrate(NarrationMessage("x" * 400, "fr")))
            await drain(ws, until_type="narrate")
            night = asyncio.create_task(srv.narrate(NarrationMessage("y" * 400, "fr")))
            await drain(ws, until_type="narrate")

            await asyncio.wait_for(intro, timeout=1.0)
            assert not night.done()
            await ws.send_json({"cmd": "tts_done", "data": {}})
            await asyncio.wait_for(night, timeout=1.0)


async def test_tts_done_from_second_client_unblocks_narrate():
    """Any connected client's tts_done resolves the shared future."""
    engine, srv = make_tts_server()
    app = make_app(srv)
    async with TestServer(app) as ts:
        async with aiohttp.ClientSession() as session:
            async with await ws_connect(ts, session) as ws1:
                async with await ws_connect(ts, session) as ws2:
                    narrate_done = asyncio.Event()

                    async def _run_narrate():
                        await srv.narrate(NarrationMessage("Wolves awaken", "fr"))
                        narrate_done.set()

                    narrate_task = asyncio.create_task(_run_narrate())

                    # ws1 receives narrate
                    await drain(ws1, until_type="narrate", timeout=2.0)
                    # ws2 also receives it
                    await drain(ws2, until_type="narrate", timeout=2.0)

                    # ws2 sends tts_done
                    await ws2.send_json({"cmd": "tts_done", "data": {}})

                    await asyncio.wait_for(narrate_done.wait(), timeout=2.0)
                    assert narrate_done.is_set()
                    await narrate_task  # clean up the task before teardown


async def test_a_line_keeps_its_length_with_no_page_open():
    """The game must not race ahead because everyone has left."""
    engine, srv = make_tts_server()
    started = asyncio.get_running_loop().time()
    await srv.narrate(NarrationMessage("nobody home", "fr", audio_seconds=0.3))
    assert 0.25 < asyncio.get_running_loop().time() - started < 1.0


async def test_a_line_ends_on_time_when_the_last_page_leaves_during_it():
    engine, srv = make_tts_server()
    async with TestServer(make_app(srv)) as ts, aiohttp.ClientSession() as session:
        ws = await ws_connect(ts, session)
        started = asyncio.get_running_loop().time()
        line = asyncio.create_task(srv.narrate(NarrationMessage("x", "fr", audio_seconds=0.6)))
        await drain(ws, until_type="narrate")
        await ws.close()
        await line
    assert 0.5 < asyncio.get_running_loop().time() - started < 2.0


async def test_an_answer_for_another_line_is_ignored():
    """A page that reconnects while still playing an old line must not cut the new one."""
    engine, srv = make_tts_server()
    async with TestServer(make_app(srv)) as ts, aiohttp.ClientSession() as session:
        async with await ws_connect(ts, session) as ws:
            ids = []
            for text in ("old", "new"):
                line = asyncio.create_task(srv.narrate(NarrationMessage(text * 200, "fr")))
                ids.append((await drain(ws, until_type="narrate"))[-1]["data"]["line"])
            assert ids[0] != ids[1]
            await ws.send_json({"cmd": "tts_done", "data": {"line": ids[0]}})
            await ws.send_json({"cmd": "get_state"})
            await drain(ws, until_type="snapshot")
            assert not line.done()
            await ws.send_json({"cmd": "tts_done", "data": {"line": ids[1]}})
            await asyncio.wait_for(line, timeout=1.0)


async def test_line_ids_are_not_reused_after_a_reload():
    ids = []
    for _ in range(2):
        engine, srv = make_tts_server()
        async with TestServer(make_app(srv)) as ts, aiohttp.ClientSession() as session:
            async with await ws_connect(ts, session) as ws:
                line = asyncio.create_task(srv.narrate(NarrationMessage("first", "fr")))
                ids.append((await drain(ws, until_type="narrate"))[-1]["data"]["line"])
                await ws.send_json({"cmd": "tts_done", "data": {}})
                await line
    assert ids[0] != ids[1]


async def test_a_page_that_stops_answering_costs_one_wait_not_one_per_line(monkeypatch):
    """A locked phone can stay connected without playing or answering anything."""
    monkeypatch.setattr(game_server, "NARRATION_MARGIN", 0.5)
    engine, srv = make_tts_server()

    async def seconds_for_a_line():
        started = asyncio.get_running_loop().time()
        await srv.narrate(NarrationMessage("x", "fr", audio_seconds=0.2))
        return asyncio.get_running_loop().time() - started

    async with TestServer(make_app(srv)) as ts, aiohttp.ClientSession() as session:
        async with await ws_connect(ts, session) as ws:
            assert await seconds_for_a_line() > 0.6
            assert await seconds_for_a_line() < 0.5
            assert await seconds_for_a_line() < 0.5
            # Anything it sends means it is back, and may need the margin again.
            await ws.send_json({"cmd": "get_state"})
            await drain(ws, until_type="snapshot")
            assert await seconds_for_a_line() > 0.6


async def test_narrate_broadcasts_to_all_clients():
    """Both clients receive the narrate message."""
    engine, srv = make_tts_server()
    app = make_app(srv)
    async with TestServer(app) as ts:
        async with aiohttp.ClientSession() as session:
            async with await ws_connect(ts, session) as ws1:
                async with await ws_connect(ts, session) as ws2:
                    narrate_task = asyncio.create_task(srv.narrate(NarrationMessage("Both hear this", "en")))

                    msgs1 = await drain(ws1, until_type="narrate", timeout=2.0)
                    msgs2 = await drain(ws2, until_type="narrate", timeout=2.0)

                    assert msgs1[-1]["data"]["text"] == "Both hear this"
                    assert msgs2[-1]["data"]["text"] == "Both hear this"

                    # Resolve
                    if srv._tts_future and not srv._tts_future.done():
                        srv._tts_future.set_result(None)
                    await asyncio.wait_for(narrate_task, timeout=1.0)


# ═══════════════════════════════════════════════════════════════════════════════
# get_config exposes tts_mode
# ═══════════════════════════════════════════════════════════════════════════════

async def test_get_config_exposes_browser_output():
    engine, srv = make_tts_server(audio_source="tts", audio_output="browser")
    app = make_app(srv)
    async with TestServer(app) as ts:
        async with aiohttp.ClientSession() as session:
            async with await ws_connect(ts, session) as ws:
                await ws.send_json({"cmd": "get_config"})
                msgs = await drain(ws, until_type="config", timeout=2.0)
                config = msgs[-1]["config"]
                assert config.get(CONF_AUDIO_OUTPUT) == "browser"
                assert config.get(CONF_AUDIO_SOURCE) == "tts"


async def test_get_config_exposes_ha_output():
    engine, srv = make_tts_server(audio_source="tts", audio_output="ha")
    app = make_app(srv)
    async with TestServer(app) as ts:
        async with aiohttp.ClientSession() as session:
            async with await ws_connect(ts, session) as ws:
                await ws.send_json({"cmd": "get_config"})
                msgs = await drain(ws, until_type="config", timeout=2.0)
                config = msgs[-1]["config"]
                assert config.get(CONF_AUDIO_OUTPUT) == "ha"


# ═══════════════════════════════════════════════════════════════════════════════
# Full game flow: narrate interleaved with game events
# ═══════════════════════════════════════════════════════════════════════════════

async def test_game_flow_proceeds_after_tts_done():
    """Full game flow where the test client plays the tts_done responder role."""
    engine, srv = make_tts_server(audio_source="tts", audio_output="browser")
    app = make_app(srv)
    async with TestServer(app) as ts:
        async with aiohttp.ClientSession() as session:
            async with await ws_connect(ts, session) as ws:
                # Start the game
                await ws.send_json({
                    "cmd": "start_game",
                    "data": {
                        "players": ["Alice", "Bob", "Carol"],
                        "roles": ["werewolf", "villager", "villager"],
                    },
                })
                for _ in range(3):
                    await answer(ws, await wait_prompt(ws, "reveal", timeout=3.0))

                # The wolf's prompt opens once the night narration has been confirmed.
                wolf = await wait_prompt(ws, "night_action", "werewolf", timeout=3.0)
                await answer(ws, wolf, target=wolf["picks"]["target"]["options"][0])

                # Eventually game reaches day (or game_over if only 1 villager left)
                msgs = await drain(
                    ws,
                    until_type="snapshot",
                    predicate=lambda m: m.get("state", {}).get("phase") in ("day", "game_over"),
                    timeout=5.0,
                )
                final_phase = msgs[-1]["state"]["phase"]
                assert final_phase in ("day", "game_over")
                await srv.async_shutdown()
