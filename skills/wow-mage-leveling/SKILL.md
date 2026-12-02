---
name: wow-mage-leveling
description: Use when supervising a low-level WoW Forever mage on Windows for neutral-mob grinding, movement drills, recovery or encounters during travel and gathering.
---

# Mage leveling

## Pick the pull

Prefer open grassland with isolated neutral plainstriders or zhevras. At level 14, start with level 13–14 targets. At level 15, try level 14–15 targets. Review XP, health and mana recovery time, extra pulls and operator interventions at level 16 before extending the grind. Nameplate color shows hostility; use level and actual XP to judge the return.

From outside aggro range, inspect both sides of the target and the ground behind the mage. A raptor crossing the retreat route is reason to wait or move. Stop near a blind crest before looking over it. Account for accompanying wolves and nearby patrols. Before a pull or after resurrection, check Frost Armor, Arcane Intellect, health and mana.

## Fight and recover

With one manageable attacker, face it on the current patch of ground. Confirm facing with the selected nameplate and a successful cast. A facing error calls for a right-button turn toward the last visible side and another cast check. Target coordinates were unavailable for a live neutral zhevra even when player coordinates worked.

| Current mage binding | Use |
| --- | --- |
| 3 | Existing cast-sequence macro: Frostbolt, Fireball, Fireball. Set up the macro on the character before use. |
| Q | Instant finisher |
| R, then S | Frost Nova followed immediately by a 2.6-second backstep; resume casting on release while still facing the target |
| Ctrl+3 / Ctrl+2 | Frost Armor / Arcane Intellect when missing or expiring |
| Left arrow | Turn left; the retreat assumes 180 degrees per second |

For a supervised preselected pull use [single_pull.py](scripts/single_pull.py). First health loss is a proxy for melee contact. Watch for ranged hits, resists and blocked retreats. Two confirmed attackers or an unfavorable damage trade call for disengagement. Root close pursuers if available and run along previously checked ground. Verify combat has ended, loot when safe, and eat and drink as needed before the next pull.

## Under attack while traveling or gathering

At the first incoming attack, cancel movement toward the objective or cancel gathering. Identify and face the attacker. If it is alone, assess health, mana, incoming damage and nearby patrols. Kill a manageable attacker before resuming the route. If a second joins or the fight turns against the mage, interrupt offense and leave promptly. Check the route again after recovery.

The operator handles this decision during travel and gathering. The single-pull runtime starts before combat with a healthy selected target. Its retreat stops on disengagement or after eight seconds of forward movement. It cannot navigate around a new obstacle.

## Move and navigate

Use a rear camera, WASD for short moves, and autorun with right-button drag for longer bends. On flat ground, verify movement by changes in position and facing. Compare a nearby landmark with a distant one. With the current bindings A/D strafe. Leave click-to-move off for routine navigation. Avoid FlipCameraYaw, which previously left the camera offset.

For short running turns, [run_bend.py](scripts/run_bend.py) takes a horizontal drag and up to three seconds of running after the turn. Start stationary with BUTTON4 bound to autorun and a clear exit. A tested example is `-75 0.7`. Check bindings after relogging. Use visible road junctions, gates and slopes as waypoints. Skirt camps and tree roots, and jump only with a visible landing. For longer transfers compare known flight paths with walking, accounting for travel to the flight master and fare.

When questing, group nearby objectives and use the optional Questie lookup in the [repository guide](../../README.md). Confirm actual spawns visually and progress from the quest counter. At town stops check bag space and durability, repair as needed and sell gray items while retaining supplies, materials, quest items and potential upgrades. On a corpse run, check for enemies before resurrecting at the edge of range.

## Calibration and evidence

- In one setup W for 700 ms moved about 5 yards. S for 650 ms moved about 3 yards, and A/D about 4.5 yards. A 45-pixel right drag turned roughly 6.4 degrees on one trial. Verify each correction against the current view.
- LibRangeCheck reported intervals of 35–40 and 45–100 yards outside combat. Against a level 14 zhevra, Nova and the backstep increased measured separation from 0–5 to 10–15 yards. One earlier close-range level 14 kill ended near 35% health.
- The single-pull rotation killed a level 13 plainstrider for 96 XP with about nine-tenths health remaining. The later threat addon heartbeat was verified in the client. A simulated add interrupted a held backstep in 13.4 ms on one run. End-to-end live multi-attacker escape timing remains unmeasured.
