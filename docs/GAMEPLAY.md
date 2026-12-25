# Vehicle profiles and current-car loadouts

The experimental Lua mod targets ViceHook/ViceMenu 0.16.0. Follow [installation](INSTALLATION.md#vicehook-gameplay-mod) first. The menu is **ViceMenu > Lua mods > Leonida Garage**. Use the navigation controls configured in ViceMenu; Garage registers no global keys. Runtime validation in an actual game has not been performed.

## Available local workflow

Existing profiles/restore points are retained. You can review/import definitions, edit manual collection state, names, notes/favorites and preferred loadouts, export definitions, and review local sidecar upgrade or snapshot recovery without gameplay access. The optional desktop app also works independently. These operations do not establish native vehicle ownership or restore a game save. Keep independent copies of personal JSON files.

## Retained current-car controls — currently gated

The reviewed 0.16.0 API supplies no documented pre-native host proof of offline single-player story mode. The shipped adapter refuses every current-car read/capture/binding/apply/undo, drift/restore-point capture and pending-outcome comparison before any game/native call. A user toggle is consent only. No configuration can enable the missing capability. The following implemented workflow is preserved and tested with an authored standalone host authority; it requires a legitimate documented capability plus authorized runtime validation before use with a game.

1. **Authorized offline use this session** is an additional consent request, reset on reload. It cannot replace genuine host-reported offline story authorization. Online, unknown, transitioning or lost authority denies; all later gameplay reads/effects stop.
2. Stop a non-mission car with you as the driver, outside a mission and without a wanted level. Choose **Capture current car** and give it a name. A new record starts as **observed**.
3. Open it in **Collection**. Choose the manual **owned**, **observed** or **desired** state, toggle **Favorite**, rename it or set/clear a short note. The state is your claim; the mod cannot certify native ownership.
4. Choose **Bind to current car**. Matching model keys are required. Binding is your explicit choice, valid only for that current entity/player/session. A matching model does not prove that two cars are the same persistent vehicle.
5. Choose **Capture named loadout** to save the current complete part list. Different named setups keep separate UUIDs. Capture each setup after making your desired changes through supported game/host controls.
6. After changing parts at a shop or through another tool, use **Review current-car changes** to see drift from Garage’s expected state. **Save current restore point** opens a named review; **Confirm current restore point** records the observed setup without changing the car. The pinned baseline remains. Any drift blocks native application until explicitly reviewed this way.
7. To apply a saved setup, set the manual state to **owned**, bind the intended current car, select the loadout under **Loadouts**, and inspect the added/removed part IDs. **Confirm part change** expires after 15 seconds. The car, context and current parts must remain unchanged since preview.
8. Choose a **Preferred loadout** per vehicle and use **Preview preferred loadout** for later reviews. A successful loadout application remembers that selection. It never applies automatically.
9. **Restore points** lists the pinned first baseline and up to seven more recent snapshots. Select one and confirm its part diff. Before every native change, Garage durably records the current parts as another restore point. The oldest non-baseline point is removed when the eight-point limit is reached; copy independent backups to retain more history.
10. **Preview undo last change** reverses the last verified application or restore once. This candidate survives reloads and global receipt pruning. After reloading, explicitly bind your intended current car again; its parts must still match the last verified result. An undo itself cannot be undone with that command, but before-change restore points remain available.

Full part lists cover the appearance/equipment exposed by the SDK, rather than free-text tuning commands. At most 512 part IDs can be captured and at most 64 add/remove actions can be applied in one review. Larger diffs are refused before journaling; choose a closer setup or make fewer changes. SDK builds that return an incomplete list cannot capture/apply a precise loadout. A new complete capture is required to update a saved definition; named presets cannot silently replace each other.

The menu supports 40-character names and short input notes; the file bridge permits one-line notes up to 2,000 characters. Capacity is 128 records and 12 presets per record, with a combined 768 KiB ledger limit. The optional desktop collection has its own larger limits. There is no automatic discovery or matching by plate, entity handle, garage slot or save file.

## Persistence and recovery

The mod's own folder contains `garage-ledger.json` (current sidecar) and `garage-backup.json` (previous verified sidecar). Copy these elsewhere while the mod is disabled for an independent backup. They are private personal data. Keep them outside source control and distribution archives.

Each profile stores the exact parts last verified or explicitly accepted for that selected car. Any unexpected difference blocks apply, restore and undo; it is never merged away automatically. This protects changes the game or another mod may have made. The binding is still your manual choice: model/part equality cannot prove the same native saved vehicle.

Before any part edit, the mod records an operation UUID, original/desired parts and a pending journal, then verifies the file's readback. Every gameplay read/effect first rechecks host-reported offline story authorization; each action also rechecks the free-roam/stationary driver context and exact expected part set. A failed action with no observed side effect can roll back only tracked changes while host authority and the exact context remain valid. Lost authority never triggers further native rollback/cleanup; the pending journal remains. An unexpected replacement, unknown context, failed rollback or failed final receipt retains a lock and does not report success.

Once a legitimate host authority is available, **Review pending outcome** compares your manually selected current car against the original and target part sets. **Acknowledge reviewed outcome** records that comparison without changing car parts. The model and complete part set must match one known outcome. This comparison does not prove durable vehicle identity or earlier operation success; choose the correct car yourself. If neither matches, retain the journal and inspect manually. The mod never automatically retries on reload.

A corrupt or unknown ledger locks the mod without resetting it. **Restore previous sidecar snapshot** previews its generation, record count and pending status. **Confirm sidecar recovery** requires both files to remain unchanged, validates the backup, copies the current file into a uniquely named `garage-quarantine-UUID.json`, verifies it, and restores the backup. Existing quarantine files are never overwritten. Recovery clears authorization and all live bindings. Restoring local definitions does not restore a game's car/save. Preserve the quarantined file and external backups to investigate older state; the rotating backup is only one generation.

Turning off authorization, leaving/entering a car, player death/spawn, mission transitions, save-start events or unloading invalidate live reviews/bindings. Restore points, preferred choices and the per-vehicle last-change candidate remain stored locally. A new binding and exact expected-parts check are required before any later application or undo. The retained implementation makes no native cleanup calls on unload; parts already applied remain. Whether a game later saves those parts is controlled by the game and is unverified here.

## Transfer with the offline app

**Export collection file** writes `garage-export.json` in the mod folder with readback verification. It contains definitions and source profile claims, without live handles, authorization, pending operations, operation receipts or local restore profiles. Imports cannot supply verified state or erase local restore points. Replacing a record’s definitions clears its current-state expectation and undo candidate; review and save the intended current car before applying again. A same-UUID model change is refused; use a distinct record for a different model. Export replaces that one export file; copy older exports elsewhere if needed.

Copy it to a separate folder and run the desktop CLI from the source checkout:

```sh
python3 -m leonida_garage --data-dir GARAGE game-import-preview --input garage-export.json --output review.json
python3 -m leonida_garage --data-dir GARAGE game-import-check --input garage-export.json --plan review.json
python3 -m leonida_garage --data-dir GARAGE game-import-apply --input garage-export.json --plan review.json
python3 -m leonida_garage --data-dir GARAGE serve
```

Read `review.json` first. Existing same-ID differences default to `keep_local`; explicitly choose `use_incoming` to replace the reviewed vehicle fields. Possible duplicates default to `skip`. Personal tags, garage allocations and other local fields appear in the diff if the incoming definition would clear them. All selected decisions commit together; changed input or a changed collection requires a new preview. Repeating the same applied plan returns its receipt. This bridge performs no game access.

To send captured definitions back:

```sh
python3 -m leonida_garage --data-dir GARAGE game-export --output garage-import.json
```

Repeat `--vehicle-id UUID` to choose particular captured records. Ordinary free-text preferences are not executable loadouts. Export validates complete captured fields, exact model/part formats, provenance, limits and preset model consistency; it refuses incomplete or ambiguous records. Outputs never overwrite existing CLI files. Sidecar names/notes use tighter limits than the desktop UI, so shorten incompatible text before export.

Copy the file into the mod folder while keeping your prior file if needed. Select **Preview import file**. Inspect each new/conflict/possible-duplicate row and changed field list. New records default to add; conflicts/possible duplicates default to keep/skip. Choose **Replace with incoming** or **Add distinct record** only after review, then **Confirm reviewed import**. It re-reads the exact file and checks the local generation. Imports change definitions, never current car parts. A separate bind/application would require the currently unavailable host capability. Missing incoming records never delete local records.

See [adapter details and test evidence](GAMEPLAY_DEVELOPER.md) for the API pin, gate semantics and runtime limitations. Rockstar retains ownership of its assets; this project distributes independently authored code and synthetic fixtures.
