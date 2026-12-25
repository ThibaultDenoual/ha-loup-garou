#!/usr/bin/env python3
"""Cut the game's pictures from scans of old prints, for www/game/img/.

Every picture is a real print in the public domain, shown as it was printed:
nothing is redrawn. A picture is one window of a scan, with the paper brought
closer to the cream of the page so that prints from different centuries sit
together. The credits shown to the players are the credit.* keys of the locale
files, and the links to each scan are in www/game/js/prints.js.

    pip install pillow numpy
    python scripts/make_prints.py SCANS_DIR

SCANS_DIR keeps the scans. The ones that are missing are downloaded (40 MB).
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import NamedTuple
from urllib.error import HTTPError
from urllib.parse import unquote
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "custom_components" / "loup_garou" / "www" / "game" / "img"
WIDEST = {"beast": 1000}   # pixels; a picture is never enlarged past its scan
WIDEST_CARD = 800
PAUSE = 10          # seconds between downloads: Wikimedia refuses scripts in a hurry
CREAM = np.array([243, 231, 203], np.float32)
INK = np.array([30, 25, 22], np.float32)

COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"
# Wikimedia asks scripts to take its 1280px copies, not the 2100px originals.
RIDER = COMMONS + "thumb/{0}/{1}_%28Rider-Waite_Smith_tarot_deck%29.png/1280px-{1}_%28Rider-Waite_Smith_tarot_deck%29.png"
EPINAL = "https://iiif.micr.io/{}/{{window}}/max/0/default.jpg"  # the Rijksmuseum's scans
WOLF, GOAT, DEVIL = (EPINAL.format(sheet) for sheet in ("TeDJy", "VjFdH", "nZCQu"))
DORE = "https://www.gutenberg.org/files/50316/50316-h/images/laf_plate_019a.jpg"


class Print(NamedTuple):
    scan: str        # {window} in the address: the server cuts it out for us
    left: int        # the window, in pixels of the full scan
    top: int
    width: int
    paper: str       # how to even the paper, see tone()
    ratio: float = 1.25


PRINTS = {
    # Rider-Waite tarot, Pamela Colman Smith, London, 1909
    "villager":    Print(RIDER.format("4/45", "Eight_of_Pentacles"), 171, 903, 837, "light"),
    "scapegoat":   Print(RIDER.format("8/8e", "The_Hanged_Man"), 96, 450, 1088, "light"),
    "sheriff":     Print(RIDER.format("f/f8", "The_Emperor"), 96, 258, 1088, "light"),
    "death":       Print(RIDER.format("d/d3", "Death"), 96, 230, 1088, "light"),
    "sun":         Print(RIDER.format("0/0a", "The_Sun"), 154, 66, 972, "light", 663 / 720),
    "back":        Print(COMMONS + "f/fc/Waite%E2%80%93Smith_Tarot_Roses_and_Lilies_cropped.jpg", 41, 249, 743, "as is"),
    # Marseille tarot, Lequart, Paris, 1890
    "seer":        Print(COMMONS + "c/ce/QP_Tarot.png", 45, 77, 702, "full"),
    "cupid":       Print(COMMONS + "c/ce/T6_Tarot.png", 45, 123, 704, "full"),
    "elder":       Print(COMMONS + "0/06/T9_Tarot.png", 45, 146, 704, "full"),
    # Popular prints, Pellerin, Épinal, about 1902
    "werewolf":    Print(GOAT, 2519, 436, 889, "full"),
    "alpha_wolf":  Print(WOLF, 1488, 400, 707, "full"),
    "hunter":      Print(WOLF, 1489, 1574, 712, "full"),
    "minion":      Print(DEVIL, 600, 359, 761, "full"),
    # The others: England, 1720; the Netherlands, 17th century; Ivan Bilibin, 1902
    "witch":       Print("https://iiif.wellcomecollection.org/image/V0025811ETC/{window}/full/0/default.jpg", 175, 59, 850, "full"),
    "justice":     Print("https://iiif.micr.io/hDTQH/{window}/max/0/default.jpg", 88, 34, 602, "full"),
    "little_girl": Print("https://archive.org/download/gri_33125011156474/gri_33125011156474_jp2.zip/"
                         "gri_33125011156474_jp2%2Fgri_33125011156474_0010.jp2", 178, 397, 1734, "light"),
    # The Wolves and the Sheep, Gustave Doré, 1867
    "moon":        Print(DORE, 133, 62, 753, "ink"),
    "beast":       Print(DORE, 20, 243, 942, "ink", 708 / 1000),
}


def height(p: Print) -> int:
    return round(p.width * p.ratio)


def scan_file(src: Path, name: str) -> Path:
    p = PRINTS[name]
    if "{window}" in p.scan:
        return src / f"{name}.jpg"
    return src / unquote(p.scan).rsplit("/", 1)[1]


def fetch(src: Path, name: str) -> None:
    p, path = PRINTS[name], scan_file(src, name)
    if path.exists():
        return
    url = p.scan.format(window=f"{p.left},{p.top},{p.width},{height(p)}")
    print("downloading", url)
    try:
        with urlopen(Request(url, headers={"User-Agent": "make-prints/1.0"}), timeout=300) as answer:
            path.write_bytes(answer.read())
    except HTTPError as refused:
        sys.exit(f"{refused}\nOpen the address in a browser, save it as {path}, and run this again.")
    time.sleep(PAUSE)


def window(src: Path, name: str) -> Image.Image:
    p = PRINTS[name]
    scan = Image.open(scan_file(src, name)).convert("RGB")
    if "{window}" in p.scan:
        return scan
    return scan.crop((p.left, p.top, p.left + p.width, p.top + height(p)))


def tone(cut: Image.Image, paper: str) -> Image.Image:
    """Bring the paper to the page's cream; leave the drawing alone."""
    if paper == "as is":
        return cut
    rgb = np.asarray(cut).astype(np.float32)
    if paper == "ink":  # black on white: ink on cream
        return _image(INK + (CREAM - INK) * rgb.mean(2, keepdims=True) / 255)
    # The paper is what is both light and grey, once the lines are blurred out.
    blurred = cut.resize((max(8, cut.width // 8), max(8, cut.height // 8)), Image.BOX)
    dots = np.asarray(blurred).astype(np.float32).reshape(-1, 3)
    light, colour = dots.sum(1), np.ptp(dots, 1)
    bare = dots[(light > np.percentile(light, 62)) & (colour < np.percentile(colour, 60))]
    gain = CREAM / np.maximum(np.median(bare, 0) if len(bare) > 30 else np.percentile(dots, 92, 0), 60)
    # A print that covers its paper with colour only gets a hint of it.
    gain = np.clip(gain, 0.85, 1.55) if paper == "full" else 1 + (np.clip(gain, 0.92, 1.25) - 1) * 0.5
    rgb *= gain
    black = np.percentile(rgb, 1) * 0.7
    return _image((rgb - black) / (1 - black / 250))


def _image(rgb: np.ndarray) -> Image.Image:
    return Image.fromarray(rgb.clip(0, 255).astype(np.uint8))


def make(src: Path, name: str) -> str:
    cut = window(src, name)
    width = min(WIDEST.get(name, WIDEST_CARD), cut.width)
    size = width, round(width * PRINTS[name].ratio)
    path = OUT / f"{name}.webp"
    tone(cut, PRINTS[name].paper).resize(size, Image.LANCZOS).save(path, quality=82, method=6)
    return f"{path.name}  {size[0]}×{size[1]}  {path.stat().st_size // 1024} KB"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    src.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in PRINTS:
        fetch(src, name)
    with ProcessPoolExecutor(max_workers=3) as pool:
        for line in pool.map(partial(make, src), PRINTS):
            print(line)


if __name__ == "__main__":
    main()
