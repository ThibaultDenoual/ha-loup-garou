#!/usr/bin/env python3
"""
Console game — plays a whole game in the terminal, without Home Assistant.

Usage:
    python run_console.py [--language en]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Make `custom_components` importable
sys.path.insert(0, str(Path(__file__).parent / "custom_components"))

from loup_garou.console.console_runner import ConsoleRunner
from loup_garou.const import DEFAULT_LANGUAGE, LANGUAGES


def main() -> None:
    parser = argparse.ArgumentParser(description="Play Loup Garou in the terminal")
    parser.add_argument("--language", choices=LANGUAGES, default=DEFAULT_LANGUAGE)
    asyncio.run(ConsoleRunner(language=parser.parse_args().language).run())


if __name__ == "__main__":
    main()
