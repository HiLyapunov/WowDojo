# WowDojo

WowDojo collects supervised movement and combat drills for a low-level mage in World of Warcraft Forever on Windows. The combat entry point runs one preselected pull. The operator chooses the target and checks terrain, patrols and the retreat route.

## Repository guide

| Component | Purpose |
| --- | --- |
| [Mage leveling skill](skills/wow-mage-leveling/SKILL.md) | Target selection, facing, recovery and handling an attack during travel |
| [Single pull](skills/wow-mage-leveling/scripts/single_pull.py) | Cast rotation, Frost Nova, backstep and finisher |
| [Threat response](skills/wow-mage-leveling/scripts/threat_response.py) | Read the addon signal and interrupt an action to retreat |
| [WowDojoThreat](tools/WowDojoThreat/) | Forever addon reporting combat, multiple attackers and nearby hostiles |
| [Windows input](tools/wow-input/server.py) and [running turn](skills/wow-mage-leveling/scripts/run_bend.py) | Foreground-client gestures and a short autorun drill |
| [Questie lookup](tools/questie-lookup.mjs) | Optional offline lookup with Node.js and a local database snapshot |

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

## Optional Questie data

Place your own `QuestieDB_Forever.toc` in `outputs/questie/`. For Fungal Spores the lookup chain is `Quest 848`, `Item 5012`, then `Object 3640`. For example, run `node tools/questie-lookup.mjs Object 3640` from the repository root. Object field 4 contains candidate spawn coordinates grouped by zone. Local snapshots and outputs are ignored by Git.
