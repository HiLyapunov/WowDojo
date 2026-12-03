# WowDojo

WowDojo collects supervised movement and combat drills for a low-level mage in World of Warcraft Forever on Windows. The combat entry point runs one preselected pull. The operator chooses the target and checks terrain, patrols and the retreat route.

## Repository guide

| Component | Purpose |
| --- | --- |
| [Mage leveling skill](skills/wow-mage-leveling/SKILL.md) | Target selection, facing, recovery and handling an attack during travel |
| [Town skill](.agents/skills/wow-town/SKILL.md) and [Orgrimmar routes](.agents/skills/wow-town/orgrimmar.md) | Auction house, mailbox and verified mage-trainer approach |
| [Unstuck skill](.agents/skills/wow-unstuck/SKILL.md) | Short observed corrections around doors, pillars and terrain |
| [Bounded controller](tools/wow-input/travel_server.py) | Resident movement, cast bursts and Nova/backstep with foreground and Escape checks |
| [Single pull](skills/wow-mage-leveling/scripts/single_pull.py) | Cast rotation, Frost Nova, backstep and finisher |
| [Threat response](skills/wow-mage-leveling/scripts/threat_response.py) | Read the addon signal and interrupt an action to retreat |
| [WowDojoThreat](tools/WowDojoThreat/) | Forever addon reporting combat, multiple attackers and nearby hostiles |
| [Windows input](tools/wow-input/server.py) and [running turn](skills/wow-mage-leveling/scripts/run_bend.py) | Foreground-client gestures and a short autorun drill |
| [Questie lookup](tools/questie-lookup.mjs) | Optional offline lookup with Node.js and a local database snapshot |
| [Fishing](tools/fishing-audio/README.md) | Process audio splash detection and repeated cast/reel input |

## Run a decision check

Use Windows Python 3 with Pillow installed. From the repository root:

```powershell
python -B skills/wow-mage-leveling/scripts/single_pull.py
```

The default invocation checks six rotation decisions without sending input to the game.

## Prepare one live pull

1. Point `WOWDOJO_CLIENT` at the full path to your Forever `Wow.exe` if it differs from the existing default in `server.py`.
2. Copy the entire `tools/WowDojoThreat` folder into the client's `Interface/AddOns` directory and reload the UI. The addon targets interface 16001. LibRangeCheck-3.0 supplies range estimates when available.
3. Use the calibrated **1920 × 1080** layout or adapt the sampling coordinates first. The player and target green health rows start at **(703, 760)** and **(1121, 770)**. The small blinking indicator belongs at the top center. Resolution alone does not establish that the frames line up.
4. Verify the mage's actual bindings against the skill. With the game in the foreground, face one healthy melee target in range, check mana and inspect the ground behind the mage. Run the entry point with `--live` for one encounter. Escape or a focus change interrupts input.

Travel and gathering require operator supervision. The addon can miss enemies before a visible nameplate, threat change or combat-log event exposes them. The retreat assumes a clear corridor and a calibrated turn rate. Check terrain again if the retreat times out.

## Continuous supervised travel

`tools/wow-input/travel_server.py` keeps the input process resident and executes one bounded road segment per request. Set `WOWDOJO_CLIENT` to the actual game executable and start with `python -B tools/wow-input/travel_server.py --port 18766 --token <random-token-at-least-32-characters>`. It binds only to `127.0.0.1`; every request requires `X-WowDojo-Token`. `GET /health` is read-only. `POST /action` accepts one of these JSON bodies:

```json
{"action":"move","key":"W","duration_ms":8000}
{"action":"turn","key":"Left","duration_ms":250}
{"action":"segment","turn":"Right","turn_ms":250,"move_ms":8000}
```

Moves accept W/A/S/D for 20–12000 ms, arrow-key turns 20–1500 ms, and a turn-plus-forward segment must total at most 12000 ms. Confirm the current arrow-key bindings and calibrate rotation before combining it with forward movement. Use longer segments only on already visible clear roads; shorten them near junctions, edges, doors and NPCs. Requests are serialized, keys are released after every action, and Escape or loss of foreground focus interrupts within the 10 ms polling cadence. No input is held while waiting for the next request. Stop the process after the travel session. `python -B tools/wow-input/travel_server.py --self-test` tests validation, release and interruption with a fake backend, without importing the Windows input module or touching the game.

For a file queue, replace `--port 18766` with `--mailbox outputs/travel/ipc` when launching from the repository root. Only this fixed workspace directory is accepted. After the process reports `ready`, atomically write `request.json` containing `{"id":"<new-lowercase-UUID>","token":"<token>","action":{"action":"move","key":"W","duration_ms":8000}}`. Wait for `response.json` with the matching `id` before submitting the next request. A successful response contains `result`; a failure contains `error`. The process polls every 10 ms, serializes actions, and never executes the same UUID twice, including failures. Preexisting requests are ignored on startup; idle polling holds no input. The token and action limits are identical to HTTP mode.

### Supervised combat actions

The same controller accepts `{"action":"cast","duration_ms":6000}` (500–6000 ms) to press the existing key-3 macro every 300 ms, and `{"action":"nova_backstep"}` to press R then hold S for 2600 ms. Confirm the current character's bindings first. Inspect a fresh game view after each action; success means the input finished, not that a spell hit or a target died. If the game reports out of range, approach along visible clear ground and check again. Avoid Nova near neutral creatures that it could pull. Stop on operator takeover.

These actions do not use the single-pull runtime's fixed health sampling coordinates. Target selection, range, patrols, health and kill confirmation remain the supervisor's responsibility. Test the cast helper without game input using `python -B tools/wow-input/bounded_cast.py --self-test`.

## Optional Questie data

Place your own `QuestieDB_Forever.toc` in `outputs/questie/`. For Fungal Spores the lookup chain is `Quest 848`, `Item 5012`, then `Object 3640`. For example, run `node tools/questie-lookup.mjs Object 3640` from the repository root. Object field 4 contains candidate spawn coordinates grouped by zone. Local snapshots and outputs are ignored by Git.
