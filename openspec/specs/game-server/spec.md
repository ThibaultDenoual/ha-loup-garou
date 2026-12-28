# game-server Specification

## Purpose

Defines the aiohttp WebSocket server that bridges browser clients to the game engine:
connection handling, command dispatch, state/event broadcasting, browser-TTS
handshake, and client-safe error reporting — usable both inside Home Assistant and by
the standalone dev server.

## Requirements

### Requirement: Connection lifecycle

The server SHALL accept WebSocket connections at its registered path, track each open socket in a client set, and remove it when the connection closes or errors.

#### Scenario: Client disconnect
- **WHEN** a client's socket closes
- **THEN** the server SHALL stop broadcasting to that socket

### Requirement: Message payload validation

The server SHALL parse each text frame as JSON; malformed JSON SHALL receive an error message with code `bad_request` and message "Invalid JSON message.", and a JSON payload that is not an object SHALL receive an error with code `bad_request` and message "WebSocket message must be a JSON object."

#### Scenario: Non-object payload
- **WHEN** a client sends a JSON array as a message
- **THEN** the server SHALL reject it with `bad_request` without dispatching

### Requirement: Command dispatch

The server SHALL route recognized commands — `start_game`, `begin_night`, `submit_night_action`, `submit_pending_action`, `begin_vote`, `resolve_vote`, `elect_sheriff`, `get_state`, `get_config`, `get_entities`, `save_config`, `tts_done` — to the engine or callbacks; an unrecognized command SHALL return `{"type": "error", "msg": "unknown command: <cmd>"}`.

#### Scenario: State query
- **WHEN** a client sends `get_state`
- **THEN** the server SHALL reply with `{"type": "state", "state": ...}` for that socket only

#### Scenario: Sheriff election broadcast
- **WHEN** `elect_sheriff` succeeds
- **THEN** the server SHALL broadcast updated public state to all clients

### Requirement: Single concurrent night

`begin_night` SHALL start the night sequence as a background task only when no night task is already running; otherwise it SHALL warn and ignore the request.

#### Scenario: Duplicate begin_night
- **WHEN** `begin_night` arrives while a night is in progress
- **THEN** the server SHALL not start a second night

### Requirement: Client-safe error handling

Dispatch SHALL map `KeyError` to `bad_request` with "Missing required field: <name>", other `TypeError`/`ValueError` to `bad_request` with the generic "Invalid request." text, and any unexpected exception to `internal_error` with "An internal error occurred. Check the server logs." — never leaking raw exception text, paths, or stack traces to clients.

#### Scenario: Runtime failure in command
- **WHEN** an engine call raises `RuntimeError("/private/path/secret")`
- **THEN** the client SHALL receive only the sanitized internal error message

### Requirement: Player names checked on start

`start_game` SHALL apply the setup screen's rules to the player names before dealing: at least 3 players, no empty name, at most 20 characters, no `{` or `}`, and no two names that differ only by case. Names SHALL be trimmed first. The roles SHALL include at least one Werewolf or Alpha Wolf; the Minion does not count. A broken rule SHALL return `{"type": "error", "code": "invalid_setup", "reason": <reason>}`, where the reason (`need_players`, `empty_name`, `long_name`, `bad_chars`, `duplicate`, `need_wolf`) names the `ui.setup.hint.<reason>` key the browser shows, and the game SHALL stay in setup.

#### Scenario: Duplicate names from a scripted client
- **WHEN** a client sends `start_game` with players `Alice`, `Bob` and `alice `
- **THEN** the server SHALL reply with `invalid_setup` and reason `duplicate`, and no game SHALL start

### Requirement: Engine event broadcasting

`wire_events()` SHALL subscribe to engine lifecycle events (`game_started`, `phase_changed`, `night_resolved`, `day_started`, `vote_started`, `vote_resolved`, `game_over`) and broadcast full public state, and SHALL broadcast `player_eliminated`, `night_role_wake`, and `night_role_sleep` as typed events to every connected client.

#### Scenario: Elimination sync
- **WHEN** a player is eliminated
- **THEN** clients SHALL receive the `player_eliminated` event followed by updated state

### Requirement: Wake-event enrichment

For each `night_role_wake` broadcast the server SHALL resolve `pending_kills` entries into `pending_kill_players` player objects, and for the witch it SHALL merge `get_role_public_state("witch")` (witch id and potion availability) into the payload.

#### Scenario: Witch potion state
- **WHEN** the witch wakes
- **THEN** the broadcast SHALL include `witch_id`, `witch_save_available`, and `witch_poison_available`

### Requirement: Browser TTS handshake

In browser TTS mode the server SHALL broadcast `{"type": "narrate", "data": {"text", "lang", "line", "audio_url"?, "audio_seconds"?}}`, block until a client sends `tts_done`, and release after the line's expected length (the clip's `audio_seconds`, or an estimate from the text) plus `NARRATION_MARGIN`, so narration can never stall the game nor cut a long clip short; with no connected clients, or once the last one leaves during the line, the line SHALL last its expected length, so the game keeps its pace for whoever comes back. A new line SHALL release the one in progress, which the browser drops without a `tts_done`, and SHALL keep its own wait.

`line` SHALL be unique, across reloads too. A `tts_done` that names another line SHALL be ignored; one that names none is for the line in progress.

Once a line has gone unanswered, the next ones SHALL last their expected length, without `NARRATION_MARGIN`, until a client sends anything again.

#### Scenario: No clients connected
- **WHEN** `narrate` is called with an empty client set
- **THEN** it SHALL return after the line's expected length

#### Scenario: Last client leaves during a line
- **WHEN** the only page closes while a line plays
- **THEN** the line SHALL end when it would have, without `NARRATION_MARGIN`

#### Scenario: Page still playing an old line
- **WHEN** a page reconnects during a line and sends the `tts_done` of an earlier one
- **THEN** the line in progress SHALL go on

#### Scenario: Locked phone that stays connected
- **WHEN** the only page stops answering for several lines
- **THEN** only the first of them SHALL take `NARRATION_MARGIN` longer

### Requirement: Demo games

The server SHALL play one scripted demo at a time, to its end even when every page has left, and broadcast `demo_started`, `demo_step`, then `demo_finished`, `demo_stopped` or `demo_error`. `get_demos` SHALL reply with the presets and a `status`: the running demo's preset and last step; or, once, the result of a demo that ended with no page open; or null. Both `stop_demo` and `abandon_game` SHALL stop a running demo.

#### Scenario: Page opened during a demo
- **WHEN** a client sends `get_demos` while a demo runs
- **THEN** `status` SHALL be `{"preset", "running": true, "step"}`

#### Scenario: Demo ended with nobody there
- **WHEN** a demo ends with no client connected, then a page sends `get_demos` twice
- **THEN** the first reply SHALL carry `{"preset", "running": false, "result"}`, and the second a null `status`

### Requirement: Debug log

At debug level the server SHALL log each phase, a demo's start, steps and end, the winner, each line nobody was there to play, and the last page leaving. It SHALL NOT log who holds which role.

#### Scenario: Line with no page open
- **WHEN** a line is narrated with no client connected
- **THEN** the log SHALL name the kind of line, not its text

### Requirement: Configuration bridge

The server SHALL expose its in-memory config via `get_config`, and on `save_config` SHALL invoke a registered save callback (when present) then broadcast the resulting config; it SHALL provide HA entity discovery through a `get_entities` callback returning speaker and light entity lists.

#### Scenario: Entities when no callback
- **WHEN** `get_entities` arrives and no callback is registered
- **THEN** the server SHALL reply with an empty entities payload
