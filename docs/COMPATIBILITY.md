# Compatibility and verification

Leonida Garage 0.2.0 is a standalone offline collector utility. Its supported entry points are the CLI and authenticated loopback UI. Runtime requirements are Python 3.11+ with the standard SQLite module and a modern browser for the UI. Source-folder use needs no installer packages or network connection. It creates no global input bindings, system service, game loader or shared mutable mod state.

The validated environment is Linux with Python 3.12 and existing Chromium. Other OS/Python/browser combinations need their own runtime validation. Data/recovery folders require a reliable local filesystem with SQLite WAL, durable flush and hard-link/atomic file-creation support. Network shares or filesystems lacking those semantics are unsupported. The UI uses fetch, sessionStorage, crypto.randomUUID, Blob downloads and modern JavaScript. No remote fonts, images, data or libraries are loaded.

Schema 2/JSON format 2 adds garages and model variants. Schema 1 SQLite data requires explicit backed-up migration. Format 1 JSON can be previewed/imported directly; old review plans require a new preview. The old 0.1 app cannot open schema 2/format 2. Unknown or corrupt schemas fail without reset. Preserve a schema 1 backup and the matching older source for rollback into a separate folder.

There is **no native GTA VI support or runtime validation**. Ownership, capacity, allocations and settings are manual bookkeeping. Synthetic observation fixtures test only this project's contract and comparison/report logic. Game ownership verification, native garage persistence, store/retrieve, spawning, preset application, game save access, mission/protected-vehicle handling and online operation are unavailable. A native-enabled release requires a legitimate supported interface, exact-build offline runtime evidence, stable identity/profile/save-slot proof and a separately reviewed capability gate. No game files or runner are accessed by this release.

The independently authored original source is MIT licensed. Rockstar retains ownership of its assets and proprietary code; none are copied or included. Synthetic fixtures use original labels/local UUIDs, not fabricated game identifiers. No third-party asset pack or leaked implementation is bundled. Other mods are not dependencies, and pairwise native compatibility has not been claimed or tested.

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

[Standalone checks](https://github.com/ImPanick/leonida-garage/actions/workflows/ci.yml) is configured for pushes to `main`, pull requests and manual dispatch. The workflow uses read-only repository permissions, commit-pinned official GitHub Actions, and pinned build/browser dependencies. Downloads happen during tool/browser setup; application tests use synthetic data and local loopback services. Browser tests block and record outbound page requests.

Jobs cover standard-library tests on Linux/Python 3.11, 3.12 and 3.13, full fetched-history/private-path/credential-pattern audits, offline wheel install/reinstall/uninstall with data retention, guarded clean-source extraction/tests, and both real UI workflows with the browser revision selected by pinned Playwright. The source and runtime code contain no game binaries, third-party assets or proprietary data. CI results apply only to the displayed commit and platform; native GTA VI operation is not exercised.

To reproduce the package/archive checks after installing the pinned tools from `requirements-ci.txt`:

```sh
python3 scripts/audit_history.py
python3 -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir dist .
python3 scripts/package_smoke.py --wheel dist/leonida_garage-0.2.0-py3-none-any.whl
python3 scripts/build_public.py
python3 scripts/verify_source.py --archive dist/leonida-garage-0.2.0-source.zip
```

The history audit detects private/generated paths and common credential patterns; it is not a comprehensive secret-detection guarantee. New data, assets or dependencies require their own license/privacy review. The archive builder requires a clean committed tree; ignored local data and development notes are never recursively packaged.
