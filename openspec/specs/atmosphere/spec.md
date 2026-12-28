# atmosphere Specification

## Purpose

Defines the Home Assistant atmosphere layer that subscribes to engine events and keeps
the physical room in sync with the game: light scenes, TTS narration of phases, role
wake/sleep cues, death and vote announcements, and win celebrations, in French or
English.

## Requirements

### Requirement: Locale-driven narration

Atmosphere SHALL build narration text from the loaded locale via `t(key, **vars)`, returning empty (and thus staying silent) when a key is absent, and SHALL format `{...}` placeholders.

#### Scenario: Missing key stays silent
- **WHEN** a role has no `role.<id>.wake` text
- **THEN** Atmosphere SHALL not speak on that role's wake

### Requirement: Night fall scene and announcement

On `phase_changed` to night, Atmosphere SHALL apply the `night` light scene to configured lights and speak the night-start line. If the intro that started with the role reveal is still playing, the night SHALL wait for it.

#### Scenario: Night begins
- **WHEN** the engine transitions to night
- **THEN** configured lights SHALL move to the night scene

#### Scenario: Reveal quicker than the intro
- **WHEN** the last player confirms their role before the intro has ended
- **THEN** the lights and the night-start line SHALL start only after the intro

### Requirement: Role wake and sleep cues

On `night_role_wake` Atmosphere SHALL set the mapped per-role scene (cupid, seer, wolf, alpha, witch) and speak the role's wake line, but SHALL stay silent and change no scene for a seer `result` payload; on `night_role_sleep` it SHALL speak the sleep line and restore the night scene.

#### Scenario: Seer result muted
- **WHEN** a wake event carries a seer `result`
- **THEN** Atmosphere SHALL neither narrate nor re-light

#### Scenario: Alpha Wolf taps the player it bit
- **WHEN** the Alpha Wolf's turn ends, whether or not it bit someone
- **THEN** Atmosphere SHALL speak `role.alpha_wolf.tap`, wait `ALPHA_TAP_PAUSE` seconds, and only then speak the sleep line

### Requirement: Day announcement

On `day_started` after a night (`after: "night"`) Atmosphere SHALL apply the `day` scene, speak the no-death line when the eliminated list is empty, and otherwise announce each eliminated player by name, article, and role, except those whose death already had its live line during the night (the Hunter's target, a grieving lover). On `day_started` after a vote (`after: "vote"`) it SHALL leave the lights as they are and say nothing, since the verdict has already been narrated.

#### Scenario: Morning after a kill
- **WHEN** day starts after a night with one eliminated player
- **THEN** Atmosphere SHALL speak the with-death line using the player's name and role

#### Scenario: Hunter killed during the night
- **WHEN** the wolves kill the Hunter, who shoots someone
- **THEN** at dawn Atmosphere SHALL announce the Hunter only

#### Scenario: Day after a vote
- **WHEN** day starts after a vote that eliminated a player
- **THEN** Atmosphere SHALL change no light and speak no line

### Requirement: Live elimination narration

On `player_eliminated` Atmosphere SHALL narrate and flash the `death` scene only for causes that happen live (`hunter_shot`, `lover_grief`, `scapegoat`); wolf kills and vote eliminations SHALL be deferred to day/vote announcements. A live death SHALL set the `death` scene, narrate, then hold for `DEATH_BEAT` seconds before returning, so the next step (game over included) waits for it.

When the Hunter wakes to shoot, Atmosphere SHALL set the `death` scene and play the recorded `role.hunter.wake` line before the Hunter's choice opens.

#### Scenario: Hunter shoots the last wolf
- **WHEN** the Hunter's shot eliminates the last wolf
- **THEN** the death scene and the shot line SHALL play, and game over SHALL start only after `DEATH_BEAT`

#### Scenario: Wolf kill not double-announced
- **WHEN** a player is eliminated with cause `wolf_kill`
- **THEN** Atmosphere SHALL not narrate at the moment of death

### Requirement: Vote and game-over cues

Atmosphere SHALL speak the vote-start line, the tie or result line on vote resolution, and on game over SHALL start the winner's light show with the matching win message. When a tie kills the scapegoat, only the live `elimination.scapegoat` line SHALL tell it: the village voted nobody out.

#### Scenario: Tie with a scapegoat
- **WHEN** a tied vote eliminates the scapegoat
- **THEN** Atmosphere SHALL speak one line about that death, not two

#### Scenario: Wolves win
- **WHEN** the winner is `wolves`
- **THEN** Atmosphere SHALL start the wolves-win show and speak the wolves-win line

### Requirement: A show for each win

Each win SHALL have a show in `LIGHT_SHOWS`: wolves breathe in red, the village drifts between several colours, lovers breathe in rose and deep pink. Every light SHALL run its own loop, fading between dim and bright at a random level and pace, so that lights are not in step. Each fade SHALL last at least 1.5 s, so nothing flashes. A light switched off during the show SHALL be left alone.

#### Scenario: Lights out of step
- **WHEN** a show runs on several lights
- **THEN** each light SHALL have its own levels and fade times

### Requirement: Giving the lights back

Before its first light command of a game, Atmosphere SHALL remember every configured light, and SHALL give them back (colour, brightness, effect, on or off) through Home Assistant's `async_reproduce_state`: `LIGHTS_BACK_AFTER` seconds after the last line of a finished game, and at once when a game is stopped, a new one starts, or the entry is unloaded. The show SHALL stop first. A light that is off by then SHALL stay off, as the game never switches one off.

Home Assistant doesn't tell the look of a light that is off. A light that was off SHALL fade to `LIGHTS_OFF_LOOK` (a warm white), then go off, so that it doesn't come back on in the game's colour. Its look from before the game is lost. The next scene SHALL wait until the lights have been given back.

#### Scenario: Game quit during the night
- **WHEN** the engine returns to setup without a win
- **THEN** the lights SHALL go back at once to how the game found them

#### Scenario: Light that was off
- **WHEN** the wolves win and a light was off before the game
- **THEN** it SHALL go off again, and come on in a warm white the next time it is switched on

#### Scenario: Demo ends after a win
- **WHEN** the engine returns to setup while a win's show is running
- **THEN** the show SHALL play on until its time is up

### Requirement: Running effects are stopped

When a light is running an effect, every light command SHALL also select the light's own "no effect" entry (`Solid`, `None` or `off`, whichever its `effect_list` has), as an effect would hide the colour. The same SHALL go for a light that is off, as it comes on with its last effect.

#### Scenario: WLED light running an effect
- **WHEN** the night scene is sent to a light whose `effect_list` has `Solid`
- **THEN** the command SHALL carry `effect: Solid`

### Requirement: TTS mode behaviour

Atmosphere SHALL support `browser` TTS by delegating to `server.narrate` (which awaits the real `tts_done`), and HA output by calling `tts.speak` or `media_player.play_media` on the configured speaker; with no speaker configured in HA mode it SHALL skip speaking.

In HA mode Atmosphere SHALL wait for the speaker itself: it SHALL wait up to `SPEAKER_START_TIMEOUT` for the speaker to enter `playing`, then until it leaves `playing` (at most `SPEAKER_MAX_LINE`), then pause `SPEAKER_GAP` before the next line. It SHALL fall back to the per-phase delay (or the recorded clip length) when the speaker has no state, is already playing, or has never been seen playing; a speaker that misses its first line SHALL be logged once and use fixed delays until the speaker setting changes.

Recorded clips SHALL be sent as absolute URLs built from `get_url` (the Network settings, falling back to the local address), and as announcements when the speaker supports `MEDIA_ANNOUNCE`, as `tts.speak` does. Service calls SHALL be blocking so a refused call is logged with the speaker and the line.

"Test the narration" SHALL watch the speaker afresh and report one result to the browser: `played`, `sent` (the speaker has no state), `not_started`, `refused`, `no_url` or `no_speaker`.

#### Scenario: HA mode waits for the speaker
- **WHEN** a line is spoken in HA mode and the speaker goes from `idle` to `playing`
- **THEN** Atmosphere SHALL not return until the speaker leaves `playing`

#### Scenario: Speaker that never plays the test line
- **WHEN** "Test the narration" runs and the speaker never enters `playing`
- **THEN** the browser SHALL receive `test_audio_done` with result `not_started`

#### Scenario: Speaker without state
- **WHEN** a line is spoken in HA mode on a speaker with no state
- **THEN** Atmosphere SHALL await the phase delay mapped to that event's `delay_key`

### Requirement: Dynamic config updates

`update_config` SHALL accept a merged config and change TTS mode, speaker, lights, language, engine, and phase delays without re-wiring events.

#### Scenario: Speaker changed
- **WHEN** a new speaker entity is applied
- **THEN** subsequent narration SHALL target the new speaker

### Requirement: Role articles

Lines that name a role SHALL take its article from the locale key `role.<id>.article`, so each language says it correctly.

#### Scenario: Feminine role article
- **WHEN** announcing a witch's death in French
- **THEN** the article SHALL be "une"
