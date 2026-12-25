# Compatibility and verification

Leonida Garage 0.4.1 has an offline collector CLI/loopback UI and a separate experimental ViceHook current-car loadout mod. The offline collector has actual Linux runtime evidence. The shipped Lua entry permits local sidecar workflows; current-car reads/effects are gated because the reviewed host API lacks pre-native offline story authorization. The retained gameplay implementation has authored-host fixture evidence only. Runtime requirements are Python 3.11+ with the standard SQLite module and a modern browser for the UI. Source-folder use needs no installer packages or network connection. The collector creates no global input bindings or system service. Gameplay uses ViceMenu navigation and original Lua scripts in its own mod folder.

The validated environment is Linux with Python 3.12 and existing Chromium. Other OS/Python/browser combinations need their own runtime validation. Data/recovery folders require a reliable local filesystem with SQLite WAL, durable flush and hard-link/atomic file-creation support. Network shares or filesystems lacking those semantics are unsupported. The UI uses fetch, sessionStorage, crypto.randomUUID, Blob downloads and modern JavaScript. No remote fonts, images, data or libraries are loaded.

Schema 2/JSON format 2 adds garages and model variants. Schema 1 SQLite data requires explicit backed-up migration. Format 1 JSON can be previewed/imported directly; old review plans require a new preview. The old 0.1 app cannot open schema 2/format 2. Unknown or corrupt schemas fail without reset. Preserve a schema 1 backup and the matching older source for rollback into a separate folder.

The [gameplay mod](GAMEPLAY.md) implements capture, guarded exact part diffs, reviewed current-car application, durable per-vehicle restore points/undo and sidecar persistence and definition import/export against the public ViceHook/ViceMenu 0.16.0 API. Positive menu/boundary fixtures supply a separate authored authority. Negative tests execute the unmodified shipped entry and verify no game calls even after user consent; **actual GTA VI runtime compatibility is unproven**. No game files or runner were accessed during development. Native garage ownership/identity, persistence, spawn/store/retrieve and save-file access remain unavailable. Garage allocations and ownership are manual bookkeeping. Online use is unsupported. The [developer boundary document](GAMEPLAY_DEVELOPER.md) records the pinned SDK, missing host-authority capability, inferred upstream online refusal check, guard limitations and required runtime evidence.

The independently authored original source is MIT licensed. Rockstar retains ownership of its assets and proprietary code; none are copied or included. Synthetic fixtures use original labels/local UUIDs, not fabricated game identifiers. No third-party asset pack or leaked implementation is bundled. The offline app has no mod dependency. Gameplay requires ViceHook/ViceMenu 0.16.0; pairwise compatibility with other scripts or mods is untested. Lua changes are bounded and refuse unexpected part interference.

## Reproduce standalone checks

```sh
python3 -m unittest discover -s tests -v
python3 scripts/browser_smoke.py
python3 scripts/browser_collector_smoke.py
python3 scripts/benchmark.py
```

The standard-library tests cover real subprocess CLI and HTTP entry points, complete collector round trips, allocation races, model/variant reference protection, explicit import dependency conflicts, reviewed undo/retry recovery, schema 1 migration/rollback, physical/logical corruption, strict JSON and API access boundaries. Browser scripts use an already-installed Playwright library and `/usr/bin/chromium` (or `GARAGE_CHROMIUM`) without downloading either. They exercise original and collector UI workflows, keyboard skip navigation, labels, stored text injection, multiple tabs and narrow layouts while recording/blocking remote page requests.

The benchmark imports 2,000 original synthetic vehicles through real CLI commands, then measures actual HTTP query/dashboard responses. Timings depend on the machine/data and do not describe native game performance. The UI bounds vehicle and history rendering rather than inserting the whole collection at once.

Disk/permission tests inject failures, and a subprocess exits before transaction commit. These are not hardware power-loss or actual disk-exhaustion tests. Screen-reader/browser/OS combinations, long-lived multi-gigabyte histories, failing storage and full machine network disconnection need separate validation. Keyboard/label/layout tests are partial accessibility evidence, not a formal accessibility certification.

The server uses per-session Bearer tokens, exact Host/Origin validation, strict bounded JSON, no request-content logging and a restrictive CSP. User text renders through DOM text/value APIs. This is a local single-user interface, not an internet service or encryption boundary against another process running as the same OS user.

## Automated repository checks

[Garage checks](https://github.com/ImPanick/leonida-garage/actions/workflows/ci.yml) is configured for pushes to `main`, pull requests and manual dispatch. The workflow uses read-only repository permissions, commit-pinned official GitHub Actions, and pinned build/browser dependencies. Downloads happen during tool/browser setup; application tests use synthetic data and local loopback services. Browser tests block and record outbound page requests.

Jobs cover standard-library tests on Linux/Python 3.11, 3.12 and 3.13, full fetched-history/private-path/credential-pattern audits, offline wheel install/reinstall/uninstall with data retention, guarded clean-source extraction/tests, and both real UI workflows with the browser revision selected by pinned Playwright. The actual output audit checks positive file inventories, canonical LICENSE/NOTICE copies, per-member hashes and wheel RECORD integrity. Both package regression tests and shipped-entry runtime denials run in CI. The source and runtime code contain no game binaries, third-party assets or proprietary data. CI results apply only to the displayed commit and platform; native GTA VI operation is not exercised.

To reproduce the package/archive checks after installing the pinned tools from `requirements-ci.txt`:

```sh
python3 scripts/audit_history.py
python3 -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir dist .
python3 scripts/package_smoke.py --wheel dist/leonida_garage-0.4.1-py3-none-any.whl
python3 scripts/build_public.py
python3 scripts/verify_source.py --archive dist/leonida-garage-0.4.1-source.zip
```

The history audit detects private/generated paths and common credential patterns; it is not a comprehensive secret-detection guarantee. New data, assets or dependencies require their own license/privacy review. The archive builder requires a clean committed tree; ignored local data and development notes are never recursively packaged.

## Gameplay and cross-language checks

Follow [the Lua reproduction commands](GAMEPLAY_DEVELOPER.md#reproduce-tests) to build official checksum-pinned Lua 5.4.7 outside the source. With `GARAGE_LUA` set, run the fixture entry point and standard-library suite, then package checks from a clean committed checkout:

```sh
python3 scripts/build_gameplay.py
python3 scripts/verify_gameplay.py --archive dist/leonida-garage-0.4.1-vicehook.zip
```

The gameplay CI job runs syntax checks, the real menu entry under a restricted synthetic host, the cross-language CLI round trip and a clean extracted mod install/update/persistence/backup/uninstall lifecycle. These are original fixtures and ordinary filesystem tests, not native game runs. The source archive verifier also runs the extracted Lua tests when `GARAGE_LUA` is present. The Python-only CI matrix explicitly skips the one cross-language test when Lua is absent; the gameplay job supplies it.

All commit author/committer attribution is audited for matching GitHub handles and no-reply addresses. Public source/archive guards reject gameplay sidecar/import/export/quarantine files in addition to development notes, databases, symlinks and common credential patterns. No actual user collector/gameplay data is present in fixtures or artifacts. Configured Actions are not evidence that a remote run has completed: inspect the repository's actual run for the relevant commit. Review the actual run for the exact published commit; an older green run cannot verify later changes.

## Per-vehicle restore persistence in 0.4

Gameplay ledger v2 keeps each vehicle record's expected part set, pinned baseline, seven recent restore points, preferred setup and last successful undo candidate in the same verified sidecar transaction as the pending journal/receipt. These are local UUID-scoped records, not native saved-car IDs. Unexpected current-car parts cause a conflict; reviewed capture of the new current state is required before an operation. Imported definitions cannot import trusted runtime evidence. Gameplay exchange remains v1 and desktop SQLite remains schema2.

The public ViceHook v0.31.0 interfaces were also evaluated at commit `d6e64257c222e4eeddc9bcbf4688bb62fdeec48a`. Entity ownership tags last only while an entity exists and do not establish durable game-save identity. No documented stable garage/save-slot/ownership/transaction API sufficient for safe native garage persistence was found in the evaluated interfaces. The adapter retains exact 0.16.0 API targeting, but its shipped game calls are gated until a genuine documented host authority can authorize offline story mode before any native access. Newer versions remain refused. User confirmation and the inferred online native cannot authorize access. No game files or extraction tools were accessed. Native owned-garage enumeration/reconciliation, automatic restoration after game load, spawning/store/retrieve and guaranteed native save persistence remain unavailable.

## Legal and distribution scope

Original source/artwork is MIT-licensed; third-party reference attribution and external prerequisites are scoped in [NOTICE.md](../NOTICE.md). [Permanent release guardrails](RELEASE_POLICY.md) require original provenance, offline-only authorization and deterministic allowlists. There are no public binary releases or Actions artifacts; source installation must carry root LICENSE and NOTICE beside the Lua scripts. Current CI builds local source/gameplay ZIPs and a pure-Python wheel for checks, retains applicable notices in each and publishes no downloads. Earlier separately saved 0.4.0 Library archives lack the later NOTICE and remain historical copies. No direct Rockstar redistribution was evident in the source audit; this does not establish immunity from legal claims.
