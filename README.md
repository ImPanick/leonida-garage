# Leonida Garage

A local, offline vehicle collection and vehicle loadout manager. Add cars you own, sightings you want to remember, and wishlist entries. Save personal customization and named vehicle presets, then take your collection with you through reviewed JSON imports and exports.

```sh
python3 -m leonida_garage --data-dir /path/to/my-garage serve
```

Run from this source folder with Python 3.11 or later. Open the loopback URL printed in the terminal. No packages, account, game installation or network service are required. The UI uses only bundled HTML, CSS and JavaScript. Stop with Ctrl+C; restart with the same data directory to continue.

- Durable local UUIDs; plates can repeat. Owned, observed and desired states, favorites, tags, search, notes and archiving.
- Free-text customization and named vehicle loadouts with an active definition. These describe your preferences; they perform no game action.
- SQLite persistence, optimistic edit revisions and local before/after history.
- Field-level import diffs, explicit conflict decisions, duplicate review, stale-preview rejection, transactional imports and retry receipts.
- Verified SQLite backups, automatic backups before imports that change vehicles, and recovery into a fresh directory.
- Read-only synthetic observation comparisons and a versioned adapter contract for future supported integrations.

Ownership is a manual catalog claim. Origin metadata in an imported file is untrusted; local history records its source. This release has **no native GTA VI integration** and makes no native compatibility claim. It reads and writes only its own sidecar data, never native save files. It contains original software and synthetic examples, with no third-party game assets, game data, unknown runners or proprietary code. It is independent of Pantheon, Take a Leak and other projects.

Read [installation and removal](docs/INSTALLATION.md), the [user and recovery guide](docs/USER_GUIDE.md), [configuration](docs/CONFIGURATION.md), [compatibility](docs/COMPATIBILITY.md), and the [adapter contract](docs/ADAPTER_CONTRACT.md).

```sh
python3 -m unittest discover -s tests -v
```

Tests use temporary folders and original synthetic fixtures. The optional browser test requires an existing Playwright installation and Chromium; see [compatibility](docs/COMPATIBILITY.md).

Original code is released under the [MIT license](LICENSE). Source copies are self-contained. Contributors can enable the local source guard with `git config core.hooksPath .githooks`; `python3 scripts/build_public.py` creates a ZIP only from a clean committed tree after validating every source file.
