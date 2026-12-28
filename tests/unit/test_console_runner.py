"""The console plays through the same prompts as the browser."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from loup_garou.console.console_runner import ConsoleRunner

ROOT = Path(__file__).parent.parent.parent


async def test_console_plays_a_whole_game_from_stdin(monkeypatch, capsys):
    inputs = iter([
        "Wolf", "Ann", "Bea", "",                 # players
        "werewolf", "villager", "villager",       # roles
        "", "", "",                               # one reveal each
        "nobody",                                 # illegal: asked again
        "p1",                                     # the wolf's kill ends the game
    ])
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))

    runner = ConsoleRunner(language="en")
    await runner.run()

    assert runner._engine.get_public_state()["winner"] == "wolves"
    assert list(inputs) == []
    out = capsys.readouterr().out
    assert "wolves" in out.lower() or "werewol" in out.lower()


async def test_console_tells_each_night_death_once(monkeypatch, capsys):
    inputs = iter([
        "Wolf", "Hugo", "Tess", "Lou", "Zoe", "Max", "",
        "werewolf", "hunter", "villager", "cupid", "villager", "villager",
        "", "", "", "", "", "",                   # one reveal each
        "p2 p3",                                  # Tess and Lou are lovers
        "p1",                                     # the wolf kills Hugo...
        "p2",                                     # ...who shoots Tess, and Lou dies of grief
    ])
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    runner = ConsoleRunner(language="en")
    engine = runner._engine
    start_day = engine._start_day

    async def stop_after_dawn(*args, **kwargs):
        await start_day(*args, **kwargs)
        await engine._end_game("wolves")

    monkeypatch.setattr(engine, "_start_day", stop_after_dawn)
    await runner.run()

    out = capsys.readouterr().out
    told = [line for line in out.splitlines() if line[:1] in "☀🔫💔☠" and line.strip()]
    for once in ("Hugo takes Tess", "Hugo was devoured", "Tess", "Lou"):
        assert sum(once in line for line in told) == 1, once


def test_run_console_script_plays_a_game():
    """The documented command itself, not just the class behind it."""
    lines = ["Wolf", "Ann", "Bea", "", "werewolf", "villager", "villager", "", "", "", "p1"]
    done = subprocess.run(
        [sys.executable, ROOT / "run_console.py", "--language", "en"],
        input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=30,
    )
    assert done.returncode == 0, done.stderr
    assert "werewol" in done.stdout.lower()
