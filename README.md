# 🐺 Loup-Garou pour Home Assistant

<div align="center">

**Turn your smart home into a full Werewolf game master.**  
Lights flicker at nightfall. TTS narrates every elimination. One phone, passed around the table — that's all it takes.

[![Tests](https://github.com/ThibaultDenoual/ha-loup-garou/actions/workflows/tests.yml/badge.svg)](https://github.com/ThibaultDenoual/ha-loup-garou/actions/workflows/tests.yml)
[![Validate](https://github.com/ThibaultDenoual/ha-loup-garou/actions/workflows/validate.yml/badge.svg)](https://github.com/ThibaultDenoual/ha-loup-garou/actions/workflows/validate.yml)
[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-%3E%3D2024.7-blue.svg)](https://www.home-assistant.io)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB.svg)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![GitHub Release](https://img.shields.io/github/v/release/ThibaultDenoual/ha-loup-garou?sort=semver)](https://github.com/ThibaultDenoual/ha-loup-garou/releases)

[Installation](#-installation) · [Configuration](#%EF%B8%8F-configuration) · [Roles](#-roles) · [Development](#-development)

</div>

---

## What is this?

**Loup-Garou** (Werewolf) is a social deduction game. Villagers try to uncover hidden werewolves; werewolves try to eliminate the village before being caught.

This Home Assistant integration turns your lights and speakers into an immersive game master:

- 🌑 **Lights dim** when night falls and take each role's colour when it wakes
- 🎆 **Every win has its own light show**, then your lights go back to how they were
- 🔊 **TTS narrates** every death, vote result, and game event
- 📱 **One-phone UI** — a web app you pass between players; no app install required
- 🎭 **12 playable roles** with full night-action logic
- 🌍 **French & English** — pick the language in the game settings
- 🏠 **HA-optional** — the game engine runs standalone without Home Assistant

---

## 📸 Preview

The phone UI follows the game clock: night for secret roles and night turns, day for the morning news, dusk for the vote.

<table>
  <tr>
    <td align="center"><img src="assets/screenshots/setup.png" width="220" alt="Setup screen: the role cards and how many of each are in the game"><br><sub>Prepare the village</sub></td>
    <td align="center"><img src="assets/screenshots/reveal.png" width="220" alt="Role reveal card showing the Werewolf"><br><sub>Secret role reveal</sub></td>
    <td align="center"><img src="assets/screenshots/night-witch.png" width="220" alt="The Witch's night turn with heal and poison potions"><br><sub>The Witch wakes</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="assets/screenshots/day.png" width="220" alt="Day screen announcing a peaceful night"><br><sub>Morning news</sub></td>
    <td align="center"><img src="assets/screenshots/vote.png" width="220" alt="Village vote at dusk, phone passed voter by voter"><br><sub>The village votes</sub></td>
    <td align="center"><img src="assets/screenshots/game-over.png" width="220" alt="Game over: the village wins and every role is revealed"><br><sub>Game over</sub></td>
  </tr>
</table>

---

## ✨ Features

| Feature | Details |
|---|---|
| **Immersive atmosphere** | Smart lights + TTS narration via your HA speaker |
| **12 roles** | Villager, Werewolf, Seer, Hunter, Elder, Scapegoat, Little Girl, Witch, Cupid, Alpha Wolf, Minion, Sheriff |
| **Role reveal flow** | Tap-to-reveal on each player's turn — no accidental spoilers |
| **Sheriff election** | Double-vote mechanic fully supported |
| **Cupid's lovers** | Linked lovers die together — chain eliminations handled correctly |
| **Witch potions** | Save + poison, once each, with pending-kill preview |
| **Alpha Wolf conversion** | Convert a villager mid-game |
| **Hunter's last shot** | Drag someone along in death |
| **Scapegoat** | Dies on vote ties so the game never stalls |
| **Bilingual** | Full FR and EN locale files |
| **Zero app install** | Opens from **Loup Garou** in the Home Assistant sidebar, in the HA app or a browser |

---

## 📦 Installation

### Via HACS (recommended)

1. Open **HACS** in your Home Assistant sidebar.
2. Click the three-dot menu → **Custom repositories**.
3. Add `https://github.com/ThibaultDenoual/ha-loup-garou` with the type **Integration**.
4. Search for **Loup Garou** and download it.
5. Restart Home Assistant.

### Manual

1. Download the [latest release](https://github.com/ThibaultDenoual/ha-loup-garou/releases/latest).
2. Copy `custom_components/loup_garou/` into your HA `config/custom_components/` directory.
3. Restart Home Assistant.

---

## ⚙️ Configuration

No YAML needed.

1. Go to **Settings → Devices & Services → Add Integration** and pick **Loup Garou**. It asks no questions.
2. Open **Loup Garou** in the Home Assistant sidebar. It works in the Home Assistant app and in a browser logged into Home Assistant.
3. Tap **Back to the hub**, then open the **Game setup** tab. Every change is saved as soon as you make it.

| Setting | Choices |
|---|---|
| **Language** | French (default) or English |
| **Voice** | Text-to-speech, or the recorded voice |
| **Play narration on** | This device's browser (default), or a Home Assistant speaker |
| **Speaker** and **Text-to-speech engine** | Used when narration plays on a Home Assistant speaker |
| **Ambient lights** | The lights that follow the night and each role's turn |

Lights and a speaker are optional: by default the phone itself narrates the game. Use **Test the narration** to check your choice before the players arrive.

> **Tip:** Set the phone's screen to stay on. It gets passed between players — no accounts, no QR codes.

> **Note:** A game lives in memory. Restarting Home Assistant in the middle of a game ends it, and you start a new one.

### 🧪 Demo mode

> **Beta** — available since `v0.2.0-beta.1`. Reports and feedback welcome.

Before inviting people over, check that your lights and voice actually work. The
hub can play a scripted game on its own — no players needed, no setup.

| Scenario | What it shows you |
|---|---|
| **Quick test: the village wins** | 1 night, 1 vote |
| **The wolves win in 2 nights** | The Seer finds the wolf, but the wolves reach parity |
| **The lovers win** | Cupid links himself with another player |

Each scenario runs the real game engine, so your lights and TTS behave exactly as
they will during a real game. Press **Stop** at any point to reset back to setup.
A demo plays on if you close the page: open the hub again to follow it or stop it.

---

## 🎭 Roles

All 12 roles are included and fully playable. You pick which roles to include when setting up each game.

| Role | Team | Night action | Ability |
|---|---|---|---|
| 🧑‍🌾 **Villager** | Village | — | Votes during the day to eliminate suspects |
| 🐺 **Werewolf** | Wolves | Vote to kill | Devours one villager per night |
| 🔮 **Seer** | Village | Investigate | Learns the true role of one player each night |
| 🏹 **Hunter** | Village | On death | When eliminated, takes one player with them |
| 🧓 **Elder** | Village | — | Survives the first wolf attack; the second is fatal |
| 🐐 **Scapegoat** | Village | — | Dies instead of no-one when the vote is tied |
| 👧 **Little Girl** | Village | — | Can peek during the wolves' turn, at the table — don't get caught! |
| 🧙 **Witch** | Village | Save + poison | Two one-use potions: heal tonight's victim or poison anyone |
| 💘 **Cupid** | Village | Night 1 only | Links two lovers; if one dies, so does the other |
| 🐺👑 **Alpha Wolf** | Wolves | Convert | Once per game, converts a villager into a werewolf. Left alone, hunts for the pack |
| 🤫 **Minion** | Wolves | — | Wins if the wolves win; unknown to them, tries to find them without being caught |
| ⭐ **Sheriff** | Village | — | Elected; their vote counts double |

### Win conditions

- **Wolves win** when they equal or outnumber the remaining villagers.
- **Village wins** when all werewolves are eliminated.
- **Lovers win** when only the two linked lovers survive — regardless of their teams.

---

## 🏗️ Architecture

```
Browser (phone)  ──▶  game_server.py  (WebSocket / aiohttp)
                            │
                       game_engine.py  (pure Python, zero HA imports)
                            │ events
                       loup_garou/
                       ├── __init__.py   — wires engine + server + atmosphere
                       └── atmosphere.py — engine events → lights + TTS
```

The game engine is **completely decoupled from Home Assistant**. You can run it standalone for development or testing:

```bash
# Standalone web UI (no HA required)
python run_devserver.py --port 8099

# Console-only mode
python run_console.py
```

---

## 🛠️ Development

```bash
# Install test dependencies
pip install -r requirements_test.txt

# Run all tests
pytest

# Or one tier at a time
pytest tests/unit         # engine, roles, server logic
pytest tests/e2e          # WebSocket protocol on a bare aiohttp server
pytest tests/integration  # the integration loaded inside an in-process Home Assistant

# Coverage report
pytest --cov=custom_components/loup_garou --cov-report=term-missing
```

The test suite uses a real `GameEngine` with real role plugins — only external I/O (HA services, WebSocket clients) is mocked.
`tests/integration` goes further: Home Assistant's own loader sets up the config entry, and tests go through HA's HTTP server (static files, the authenticated WebSocket view) and record real `light`/`tts` service calls.

### Releasing

The tests cover the engine, the server and the integration inside an in-process Home Assistant, but only a real install shows the speaker, the lights and the phone together. Every release goes through a beta first.

1. Set `"version"` in `custom_components/loup_garou/manifest.json` to the new version (for example `0.2.1`) and merge it.
2. Tag a beta on `main`: `git tag v0.2.1-beta.1 && git push origin v0.2.1-beta.1`. The Release workflow checks the tag against the manifest, runs the tests and publishes a pre-release.
3. In HACS, open Loup Garou, then the three-dot menu → **Redownload**. Turn on beta versions, pick the beta, download it and restart Home Assistant.
4. Play at least one round on a phone with the speaker and lights you use: role reveal, a night, a vote, and the end of the game.
5. Fix anything that breaks and tag the next beta (`-beta.2`), or tag the release: `git tag v0.2.1 && git push origin v0.2.1`.

---

## 🤝 Contributing

Pull requests are welcome! Before adding a new role:

1. Write `tests/unit/roles/test_<role>.py` first (TDD).
2. Implement `roles/impl/<role>.py` as a `BaseRole` subclass.
3. Add locale keys to both `locales/fr.json` and `locales/en.json`.

No changes to `game_engine.py` should be needed for a new role — the engine is role-agnostic.

Please open an issue before starting large changes.

---

## 📄 License

MIT — see [LICENSE](LICENSE).

The pictures are old prints in the public domain, shown as they were printed and cut out by
[`scripts/make_prints.py`](scripts/make_prints.py). Each one is credited on its role card, and the
Rules tab links to every scan:

- Villager, Scapegoat, Sheriff, death, sun, card back: Rider-Waite tarot, Pamela Colman Smith,
  London, 1909 (Wikimedia Commons)
- Seer, Cupid, Elder: Marseille tarot, Lequart, Paris, 1890
  (Source: [gallica.bnf.fr / BnF](https://gallica.bnf.fr/ark:/12148/btv1b10539498w))
- Werewolf, Alpha Wolf, Hunter, Minion: popular prints, Pellerin, Épinal, about 1902 (Rijksmuseum)
- Witch: English woodcut, 1720 (Wellcome Collection)
- Little Girl: Ivan Bilibin, *Vasilisa the Beautiful*, 1902 (Getty Research Institute)
- Justice: Dutch woodcut, 17th century (Rijksmuseum)
- Moon and wolves: Gustave Doré, *Fables of La Fontaine*, 1867 (Project Gutenberg)

The BnF lets its scans be reused for free in non-commercial projects, with this credit.
Selling something made with those three cards needs
[a licence from the BnF](https://www.bnf.fr/fr/faire-une-utilisation-commerciale-dune-reproduction).
