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


def test_run_console_script_plays_a_game():
    """The documented command itself, not just the class behind it."""
    lines = ["Wolf", "Ann", "Bea", "", "werewolf", "villager", "villager", "", "", "", "p1"]
    done = subprocess.run(
        [sys.executable, ROOT / "run_console.py", "--language", "en"],
        input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=30,
    )
    assert done.returncode == 0, done.stderr
    assert "werewol" in done.stdout.lower()
