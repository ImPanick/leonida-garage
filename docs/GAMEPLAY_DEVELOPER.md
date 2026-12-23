# Gameplay boundary and verification

This increment implements original Lua current-car capture, exact part-diff application, explicit session binding, persistent per-vehicle restore profiles, reviewed undo, sidecar recovery and definition exchange. The real `main.lua` entry point calls the documented SDK through a dedicated boundary. Automated evidence uses an original synthetic SDK host. No game binary, game install, proprietary content or runner was accessed, and no actual GTA VI runtime compatibility is established.

## Public API target

Target: **ViceHook v0.16.0**, tag resolved to commit [`b0992801087c635fb814ad86db1603e0095e791e`](https://github.com/0x000NULL/vicehook/tree/b0992801087c635fb814ad86db1603e0095e791e), Lua **5.4.7**, API level **2**, with ViceMenu UI. Primary references are its [Lua API](https://github.com/0x000NULL/vicehook/blob/b0992801087c635fb814ad86db1603e0095e791e/docs/lua-api.md), [plugin guide](https://github.com/0x000NULL/vicehook/blob/b0992801087c635fb814ad86db1603e0095e791e/docs/PLUGINS.md), and [native signatures](https://github.com/0x000NULL/vicehook/blob/b0992801087c635fb814ad86db1603e0095e791e/sdk/inc/natives.h). The target's API says parts are uint32 and model keys are full64 Lua integers. No native hashes, headers, catalogue, SDK example implementation or upstream generated data are copied into this project. Third-party SDK material is documentation evidence, not part of the MIT source distribution.

`vicehook.lua` is the only native boundary. It uses names/signatures rather than hash literals or guessed addresses:

| Read | Signature used | Upstream confidence/status |
|---|---|---|
| Player | `PLAYER::PLAYER_PED_ID()` | Verified in pinned header |
| Current car | `PED::GET_VEHICLE_PED_IS_USING(ped, false)` | Corroborated |
| Driver | `VEHICLE::GET_DRIVER_OF_VEHICLE(car)` | Corroborated; no guessed seat number |
| Existence/death | `ENTITY::DOES_ENTITY_EXIST(entity)`, `ENTITY::IS_ENTITY_DEAD(entity)` | Public pinned signatures |
| Mission flag/speed | `ENTITY::IS_ENTITY_A_MISSION_ENTITY(car)`, `ENTITY::GET_ENTITY_SPEED(car)` | Public pinned signatures |
| Wanted | `PLAYER::GET_PLAYER_WANTED_LEVEL(ped)` | Verified-medium; entity argument per this SDK |
| Online signal | `PLAYER::IS_PLAYER_ONLINE()` | **Inferred-medium**, not independently proven |

Other boundary functions are `vh.model_key`, `vehicle_parts`, `add_part`, `remove_part`, `session`, `flow_state`, `autosave_running`, `ticks`, `version`, own-folder file read/write, pages/text prompts, events and unload callback. The adapter requires exactly `0.16.0` and API >=2. Missing functions, handler errors, nil/unknown values, partial parts and unrecognized versions fail closed. A newer SDK is not silently claimed compatible. Main checks own-folder module files before `require`, refusing incomplete installs before the SDK can fall back to unrelated shared libraries.

## Capability and identity limits

The default authorization flag is false on each reload. A user must explicitly authorize offline use and manually mark a record owned before reviewing part application. At every step, all typed guards require: online signal false; flow running and ticking, not busy; autosave false; live player/car; driver equals player; no death/mission flag/wanted level; speed in [0, 0.2]; complete bounded parts; same entity/player/model/session. A missing or unknown guard denies. Events invalidate volatile state, and every operation independently rereads guards.

These checks are not a verified anti-cheat, ownership or protection boundary. The upstream online native is inferred, the SDK may return zero after some guarded faults, mission flags do not prove all protection semantics, and native implementations/build behavior have not been independently tested. User opt-in and fixture success cannot turn those uncertainties into runtime proof. Use only authorized offline installs for later validation. No memory access, hooking, save editing, ownership setters, spawn/delete/store/retrieve or bypass logic is implemented.

The 128-record sidecar assigns local UUIDs, preserving them through interchange. Random UUID allocation checks current ledger collisions; it is not a security token. Entities and session bindings are never serialized. A saved profile UUID and the external scope `sidecar-only-not-a-game-slot` identify this mod's ledger provenance, not a game account/save slot. Native garage reconciliation still requires a separate proven persistent-identity API; the [synthetic read-only garage contract](ADAPTER_CONTRACT.md) is unchanged. Manual state/provenance and imported capture claims are unverified.

## Operation and recovery protocol

Preview binds the local generation, selected record/preset, current parts, model/entity/player/session, and monotonic tick. Confirm is single-use and expires after 15 seconds. One review has at most 64 part actions, with 512 captured parts, 12 presets/record, 128 records, 16 bounded receipts and a combined 768 KiB ledger limit. Work is synchronous and finite; no frame/timer is left applying parts in the background.

Receipt size and revision capacity are checked before journaling. Before any part action, a pending operation with UUID/original/target/kind is written using the SDK's own-folder atomic replacement and exact readback; the prior ledger is separately verified as the rotating backup. Every action verifies context and exact part-set transition. A no-effect failure can roll back tracked changes while the same guard/set remains valid. Unexpected replacement or context changes retain pending state without blind rollback. Final receipts must verify before success is reported. SDK file readback is evidence of that API's visible file state, not an independent fsync/power-loss guarantee; missing-vs-unreadable files and SDK native fault semantics remain runtime dependencies.

After reload, a pending journal locks further mutations. Recovery requires an explicit user-selected current car and exact original/target part match; acknowledgment records only that comparison. It never retries or automatically claims the same durable vehicle. Neither-match remains locked for manual investigation. Corrupt/unknown ledgers are not reset; backup recovery validates before replacing, verifies a uniquely named quarantine copy, and clears authorization/bindings. Export is available from a valid pending ledger, but imports/edits remain locked. Applied parts intentionally remain when unloading; native save behavior is unknown.

## Exchange and desktop bridge

`leonida-garage-gameplay` v1 contains only profile/export time/record definitions. The original codec rejects duplicate object keys, non-UTF8/control JSON, nonfinite/fractional/unsafe numbers, excessive nesting, trailing content, sparse lists and size overflow. Parsed objects/lists remain distinct, including empty ones. Schema validation rejects unknown keys, noncanonical UUIDs, duplicate IDs, unsorted/duplicate/zero/out-of-range parts and malformed timestamps. Models use `0x` + 16 uppercase digits; parts use `0x` + 8. User-entered names/notes are never evaluated.

In-game imports preview changed fields and retain same-ID/possible-duplicate records by default; applying rechecks exact file bytes and generation. Changes are copy-on-write and atomic at the sidecar boundary; absent records stay. Desktop `game-import-*` commands convert into the established version-2 reviewed import/receipt pipeline. `game-export` accepts only complete captured definitions with a matching origin reference and preset model. Part strings are chunked into <=1,000-character text setting fields. Ordinary settings are not executed. Read/write access is only to explicit CLI input/output files and the app's own data folder.

## Reproduce tests

```sh
python3 scripts/bootstrap_lua.py --directory /tmp/garage-lua
export GARAGE_LUA=/tmp/garage-lua/lua-5.4.7/src/lua
/tmp/garage-lua/lua-5.4.7/src/luac -p gameplay/leonida-garage/*.lua
"$GARAGE_LUA" tests/lua/test_gameplay.lua
python3 -m unittest discover -s tests -v
```

The bootstrap downloads official Lua source and verifies the [Lua.org distribution checksum](https://www.lua.org/ftp/) before building outside the repository. It is test tooling, never a shipped runtime. Lua source bootstrap requires network/make/a C compiler; application and fixture execution afterward is offline. `GARAGE_LUA` enables the Python suite's actual Lua-export → real Python CLI review/apply/export → Lua-schema interoperability test. Without it that one test is explicitly skipped.

The original fixture executes the real menu entry, documented restricted globals, SDK signatures, guard denial matrix, full64/uint32 identity, journal-before-write, stale/single-use review, external changes, rollback/no-effect faults, unexpected replacement, receipt failures, pending reload, corruption/quarantine, import diff/conflict/provenance and bounded actions. A 64-action synthetic callback has a generous 1.5-second CPU regression budget; it is not a native performance measurement. The standard-library suite also tests real desktop CLI/HTTP, SQLite concurrency/migration/recovery and bridge privacy/type/limit behavior. [Compatibility checks](COMPATIBILITY.md) describe browser/package/archive coverage.

Next runtime evidence must identify exact host/game/platform versions and authorized offline conditions, record guard return semantics, capture/reload behavior, part transition timing, save/mission interruptions, external-mod interference and recovery. Do not claim a playable release, safe native garage persistence or game compatibility on fixture evidence alone.

## Version 0.4 restore protocol

Ledger v2 adds one local profile per vehicle UUID/model: expected parts or an explicit unverified state, a pinned first baseline plus seven recent restore points, preferred preset and a last successful operation. Profiles are absent from exchange v1. Replacing imported definitions preserves existing local points but clears expectation/undo/preference; a different model cannot replace an existing UUID. New imports and legacy definitions without operation evidence remain unverified until a fresh current-car adoption review. A collection label shows a local UUID suffix, and the vehicle page shows the full local UUID. Neither is a native saved-car identity.

Every application, restore and undo requires exact equality with the profile's expected current parts. Drift yields a read-only missing/extra comparison and blocks before journal/native calls. **Save current restore point** is a separate 15-second generation/entity/session/parts-bound metadata review: it accepts observed current state and saves a new point without changing native parts. It invalidates an older undo candidate while preserving the pinned baseline and recent points. No three-way merge is attempted: part slots/fit and unrelated external upgrades are not independently established by the baseline adapter.

Before mutation, the same pending-ledger write contains a before-change checkpoint. Preflight includes checkpoint, pending journal, final per-vehicle operation and receipt space/revision capacity. A verified result atomically advances the expected parts and durable undo candidate; a successful undo clears that candidate. Global 16-receipt pruning cannot evict another vehicle's last-operation evidence. After reload, no live binding is reconstructed; the user must explicitly bind the intended current car and pass all expected-parts/context checks. Native save persistence is still unproven. A recovery acknowledgment records only the observed known outcome and clears the uncertain candidate.

Upgrade from v1 is explicit: preview validates old content and proposed v2 byte limits, confirmation rechecks exact source bytes, writes/verifies a unique `garage-preupgrade-UUID.json`, retains a backup and replaces/verifies the primary. It never calls a native. Validated older operation receipts can seed an expected observation/undo; bare definitions cannot. Pending operations remain pending through upgrade and require separate recovery. Corrupt/unknown schemas lock; restoring a v1 backup requires upgrade again. A byte/revision-capacity failure refuses rather than dropping records/points to make room. The eight-point retention policy always preserves the first baseline and drops the oldest later point.

## Evaluated newer SDK

Public v0.31.0 was evaluated at [`d6e64257c222e4eeddc9bcbf4688bb62fdeec48a`](https://github.com/0x000NULL/vicehook/tree/d6e64257c222e4eeddc9bcbf4688bb62fdeec48a), specifically its [Lua API](https://github.com/0x000NULL/vicehook/blob/d6e64257c222e4eeddc9bcbf4688bb62fdeec48a/docs/lua-api.md) and [public plugin API declarations](https://github.com/0x000NULL/vicehook/blob/d6e64257c222e4eeddc9bcbf4688bb62fdeec48a/sdk/inc/main.h). `vh.entity_owner` is an SDK cooperation tag for an entity's lifetime, not native ownership or a persistent save-slot key. Model and plate values likewise cannot identify an individual saved vehicle. The catalogue API documented there depends on reading game files through an extraction tool; this project does not use that route. No safe documented native garage identity/ownership/profile/save-slot transaction boundary sufficient for the original persistent-garage goal was found in the evaluated interfaces. Exact0.16 support is retained; newer host versions remain refused rather than being advertised compatible.

The added fixture scenarios use the actual menu entry to upgrade, capture/accept drift, restore and undo after reloading; also cover same-model record isolation, preferred settings, receipt eviction, pinned retention, import evidence separation, stale/adoption conflicts, pending/corrupt upgrades and failed retained-copy readback. Actual game evidence is still required for native saved-vehicle identity, ownership/protection, profile/save selection, part-transition/save timing, host reload behavior, safe restore against user saves and the inferred offline signal. These are concrete missing capabilities/validation, not completed native garage features.
