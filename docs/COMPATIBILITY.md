# Compatibility

Leonida Garage 0.1.0 is a standalone offline Python companion. It does not use a game process, plugin loader, injected DLL, native runner, save editor, scraped guide content, third-party assets or proprietary data. It has no required dependency on another mod.

The implemented entry points are the CLI and authenticated loopback web UI. Runtime dependencies are Python 3.11+ with its standard SQLite module and a browser for the UI. The source-folder path needs no installer packages. Linux/Python 3.12 is the current validation environment; other Python/OS combinations require their own runtime validation. Ordinary local filesystems with SQLite WAL, atomic rename and hard-link support are required. Network shares and filesystems lacking those semantics are unsupported for data/recovery directories.

The UI uses modern `fetch`, `crypto.randomUUID`, `sessionStorage`, Blob downloads and standard form controls. No remote fonts, libraries or data are loaded. The session token authenticates the local API; Host/Origin checks, bounded JSON requests and a restrictive content policy protect that interface. It is not a multiuser service or an encryption boundary against other programs running as the same OS user.

There is **no native GTA VI support or validation**. Synthetic adapter fixtures test only this project's observation contract and local diff logic. A native-enabled release would need legitimate documented API access, exact supported-build runtime evidence, stable identity across reloads, profile/save-slot proof, ownership semantics and explicit offline-mode safety. Those dependencies have not been established here. Unknown native capabilities fail closed. Native spawning, store/retrieve, equipment application, save writes and online behavior are unavailable.

## Reproduce local checks

```sh
python3 -m unittest discover -s tests -v
```

The suite exercises strict input validation, real SQLite persistence, a 120-vehicle/preset round trip, two writers, optimistic conflicts, atomic import rollback, import diff/retry behavior, backup restore/rejection, synthetic adapter gates, subprocess CLI workflows, and actual HTTP server requests through `python3 -m leonida_garage … serve`.

An optional headless browser test is in `scripts/browser_smoke.py`. It uses an **already installed** Playwright library and `/usr/bin/chromium` (or `GARAGE_CHROMIUM`). It starts the real CLI server, interacts with the actual UI and stops/cleans temporary state. It downloads no browser or dependency. Run `python3 scripts/browser_smoke.py`. Screen readers, every browser/OS, real disk exhaustion, machine power loss, large long-lived histories and native game operation need separate verification. Simulated write/permission failures demonstrate rollback paths; they are not full hardware fault validation.
