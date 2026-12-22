# Installation, update and removal

Use Python 3.11+ and a current browser. Source-folder use is completely offline and needs no package installer or downloaded dependency.

1. Extract the public source into its own folder. Keep collection data separate.
2. Open a terminal in that folder and check `python3 --version` (`python` may be the command on Windows).
3. Start `python3 -m leonida_garage --data-dir /path/to/my-garage serve`. Choose a dedicated writable local folder. Relative paths are relative to the terminal's current folder.
4. Open the exact `http://127.0.0.1:PORT/#token=…` URL printed in the terminal. Keep the terminal running. The session token is removed from the address bar after loading and kept in per-tab session storage. Refresh works in the same tab; a fresh tab needs the startup URL.
5. Stop with Ctrl+C. Restart with the same directory to retain the collection. Use `status` instead of `serve` for a full integrity check.

There is no bundled game launcher, runner, loader, injected component or native mod installer. The server binds only loopback. It is for one trusted local user; do not expose it through a public proxy. Same-user filesystem access permits reading the unencrypted database, notes and backups.

The optional conventional Python installation uses `pyproject.toml`. If setuptools 68+ is already present, `python3 -m pip install --no-deps --no-build-isolation .` installs the module and `leonida-garage` command. That build route needs build tooling; source-folder use needs none. Explicit package/static-file allowlists exclude development documents. Standard Python packaging maintains its usual distribution `RECORD` ownership receipt.

## Update from 0.1/schema 1

Stop the old server, retain the old source, and extract 0.2 into a separate source folder. Run:

```sh
python3 -m leonida_garage --data-dir GARAGE migrate
python3 -m leonida_garage --data-dir GARAGE migrate --apply
python3 -m leonida_garage --data-dir GARAGE status
python3 -m leonida_garage --data-dir GARAGE serve
```

Dry-run validates the existing schema and complete history without upgrading it. Apply acquires the writer lock, validates again, creates a verified pre-migration schema 1 backup, then upgrades tables, snapshots/history and the schema version in one transaction. IDs, source metadata, revisions and event sequences are retained. Vehicle catalog/allocation links start empty. A failed upgrade rolls back. Corrupt or unknown schemas are refused; an existing empty database is not silently initialized over.

The old app cannot open schema 2. To roll back, restore the pre-migration backup into a **new empty folder**, then use the retained matching old app against that folder. Do not overwrite the upgraded database. JSON format 1 imports work directly in 0.2 through preview; previous review plans must be generated again. JSON format 2 is not a 0.1 interchange format.

For subsequent updates, create a verified backup/export, stop the server, extract the new source separately, and inspect it against the same data directory only after following its version instructions. Do not merge SQLite files by copying them over each other; use reviewed JSON transfer.

## Remove

Stop the server and remove only the extracted source folder. Its installation owns the extracted source files and creates no system service or registry entry. For a conventional package install, use `python3 -m pip uninstall leonida-garage`. Both retain the separate data folder. Delete that folder and separately copied exports/backups only if you intend to delete the personal collection.
