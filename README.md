# Leonida Garage

An offline collector's workbench for vehicles, personal garages and vehicle loadouts. Keep owned cars, sightings and wishlist entries together; organize garage reservations, model variants, favorites, tags and notes; compare configurations and review changes before carrying a collection between installations.

```sh
python3 -m leonida_garage --data-dir /path/to/my-garage serve
```

Run from this source folder with Python 3.11+. Open the exact loopback URL printed in the terminal. No packages, account, game installation or network service are needed. All interface code is bundled. Stop with Ctrl+C; restart with the same data directory to continue.

Version **0.2.0** adds:

- Multiple personal garages with numbered capacity, collision protection, inventory and explicit allocations.
- Your own model catalog and durable variant identities, independent of each vehicle's UUID and personal model label.
- Collection dashboards, favorites, custom tags, Unicode search, combined filters, deterministic sorting and paged results.
- Base/preset configuration comparisons, reviewed edits and undo as new audited revisions.
- Resource-aware import diffs, dependency validation, transactional imports, duplicate protection and durable retry receipts.
- Verified backups, read-only diagnostics, fresh-directory recovery and explicit backed-up schema 1 migration.
- Synthetic read-only reconciliation with explicit conflict decisions and downloadable review reports.
- Keyboard navigation, labeled controls, bounded history pages and layouts tested from 320 to 1440px.

Ownership and garage reservations are manual claims. Loadouts are personal definitions. **No native GTA VI integration or runtime compatibility is claimed.** Native persistence stays behind capability gates until a legitimate supported interface and exact-build evidence exist. This project never opens game files or a game runner and never edits native saves.

The original, independently authored code is [MIT licensed](LICENSE). Rockstar retains full ownership of its assets and proprietary code; none are copied or included. Examples and test fixtures are original synthetic data. No game catalog, fabricated game IDs, third-party assets, leaked code or protection bypass is bundled. Garage is independent of Pantheon, Take a Leak and other projects.

Read [features and behavior](docs/FEATURES.md), [installation/update/removal](docs/INSTALLATION.md), [configuration and limits](docs/CONFIGURATION.md), the [user and recovery guide](docs/USER_GUIDE.md), [compatibility and verification](docs/COMPATIBILITY.md), and the [read-only adapter contract](docs/ADAPTER_CONTRACT.md).

Existing schema 1 data needs an explicit upgrade:

```sh
python3 -m leonida_garage --data-dir /path/to/my-garage migrate
python3 -m leonida_garage --data-dir /path/to/my-garage migrate --apply
```

The first command is a read-only dry run. Apply creates a validated pre-migration backup and upgrades in one transaction. Preserve it for rollback. Schema 1 JSON exports can be previewed/imported directly.

```sh
python3 -m unittest discover -s tests -v
```

Optional UI checks use an existing Playwright installation and Chromium, downloading neither: `python3 scripts/browser_smoke.py` and `python3 scripts/browser_collector_smoke.py`. `python3 scripts/benchmark.py` measures real CLI/HTTP workflows with 2,000 original synthetic vehicles in a temporary folder. These checks provide standalone evidence only.

Source copies are self-contained. Contributors can enable the source guard with `git config core.hooksPath .githooks`. `python3 scripts/build_public.py` builds a deterministic ZIP from a clean committed tree after validating every source path, mode and byte. Development documents, databases and archives are excluded.
