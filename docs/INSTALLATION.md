# Installation, update and removal

Use Python 3.11+ and a current browser. Source-folder use is completely offline and needs no package installer or downloaded dependency.

1. Extract the public source into its own folder. Keep collection data separate.
2. Open a terminal in that folder and check `python3 --version` (`python` may be the command on Windows).
3. Start `python3 -m leonida_garage --data-dir /path/to/my-garage serve`. Choose a dedicated writable local folder. Relative paths are relative to the terminal's current folder.
4. Open the exact `http://127.0.0.1:PORT/#token=…` URL printed in the terminal. Keep the terminal running. The session token is removed from the address bar after loading and kept in per-tab session storage. Refresh works in the same tab; a fresh tab needs the startup URL.
5. Stop with Ctrl+C. Restart with the same directory to retain the collection. Use `status` instead of `serve` for a full integrity check.

The optional offline app is separate from the [ViceHook script installation](#vicehook-gameplay-mod). The server binds only loopback. It is for one trusted local user; do not expose it through a public proxy. Same-user filesystem access permits reading the unencrypted database, notes and backups.

The optional conventional Python installation uses `pyproject.toml`. If setuptools 77+ is already present, `python3 -m pip install --no-deps --no-build-isolation .` installs the module and `leonida-garage` command. That build route needs build tooling; source-folder use needs none. Explicit package/static-file allowlists exclude development documents. Standard Python packaging maintains its usual distribution `RECORD` ownership receipt.

## Update from 0.1/schema 1

Stop the old server, retain the old source, and extract 0.4 into a separate source folder. Run:

```sh
python3 -m leonida_garage --data-dir GARAGE migrate
python3 -m leonida_garage --data-dir GARAGE migrate --apply
python3 -m leonida_garage --data-dir GARAGE status
python3 -m leonida_garage --data-dir GARAGE serve
```

Dry-run validates the existing schema and complete history without upgrading it. Apply acquires the writer lock, validates again, creates a verified pre-migration schema 1 backup, then upgrades tables, snapshots/history and the schema version in one transaction. IDs, source metadata, revisions and event sequences are retained. Vehicle catalog/allocation links start empty. A failed upgrade rolls back. Corrupt or unknown schemas are refused; an existing empty database is not silently initialized over.

The old app cannot open schema 2. To roll back, restore the pre-migration backup into a **new empty folder**, then use the retained matching old app against that folder. Do not overwrite the upgraded database. JSON format 1 imports work directly in 0.4 through preview; previous review plans must be generated again. JSON format 2 is not a 0.1 interchange format.

For subsequent updates, create a verified backup/export, stop the server, extract the new source separately, and inspect it against the same data directory only after following its version instructions. Do not merge SQLite files by copying them over each other; use reviewed JSON transfer.

## Remove

Stop the server and remove only the extracted source folder. Its installation owns the extracted source files and creates no system service or registry entry. For a conventional package install, use `python3 -m pip uninstall leonida-garage`. Both retain the separate data folder. Delete that folder and separately copied exports/backups only if you intend to delete the personal collection.

## ViceHook gameplay mod

Use an authorized offline installation with ViceHook **0.16.0**, Lua API 2 and **ViceMenu** already installed using their own public documentation. ViceLua alone does not display this mod's pages or text prompts. Other SDK versions are deliberately refused by the adapter. This source includes original Lua scripts; installation here does not install or modify the host.

1. From a clean committed source checkout, run `python3 scripts/build_gameplay.py`. The command audits the source allowlist and creates `dist/leonida-garage-0.4.1-vicehook.zip` without overwriting an existing archive.
2. Extract the archive to a temporary folder. Inside `leonida-garage-0.4.1-gameplay`, copy `scripts/leonida-garage` into the host's existing `scripts` folder beside `ViceMenu.asi`.
3. Confirm the resulting path is `scripts/leonida-garage/main.lua`. That folder also contains `core.lua`, `schema.lua`, `codec.lua`, `vicehook.lua`, `manifest.ini`, `LICENSE` and `NOTICE.md`. Keep both notice files with the installed scripts.
4. Select **ViceMenu > Lua mods > Reload Lua mods**, then **Leonida Garage**. Follow [gameplay usage](GAMEPLAY.md). There is no Garage-specific hotkey; the host provides navigation.

A source ZIP without Git metadata can be installed by copying the six files from `gameplay/leonida-garage` directly to that destination, then copying root `LICENSE` and `NOTICE.md` beside `main.lua`. The source ZIP retains both at its root; copying the mod folder alone omits the required notice files. The guarded builder requires a checkout so it can audit the staged/committed source; it never recursively copies personal data.

Before updating, disable the mod/reload as appropriate and copy all its personal JSON files to a separate backup folder. Replace the six code files and update `LICENSE`/`NOTICE.md`; retain `garage-ledger.json`, `garage-backup.json`, exports/imports, pre-upgrade copies and uniquely named quarantines. Gameplay ledger v2 adds local per-vehicle restore profiles; exchange v1 remains compatible. For existing v1 data, select **Review sidecar upgrade**, inspect record/pending counts, then **Confirm sidecar upgrade**. A distinct `garage-preupgrade-UUID.json` retains the exact original, and the primary update uses readback verification. This upgrade makes no native calls. Definitions without prior operation evidence require a fresh reviewed current-car restore point before application. Unknown/corrupt versions lock without reset. The desktop app remains schema 2; no 0.2/0.3-to-0.4 desktop migration is required.

The shipped 0.4.1 adapter cannot establish host-reported offline single-player story authorization from the reviewed public API. It gates current-car reads/capture/apply/undo and pending-outcome comparisons before any game/native call. User consent cannot enable them. Imported definitions, manual notes/states, preferred-loadout selection, exports and local sidecar upgrade/backup recovery remain available. The original gameplay implementation is retained for a future legitimate host capability and tested under an explicitly authored standalone authority. No native game validation is claimed.

To uninstall, disable the mod, retain the personal JSON files separately, then remove `scripts/leonida-garage`. No native rollback is attempted on unload or loss of host authorization. The retained implementation does not prove game-save persistence, and this version cannot undo an older native change while its runtime gate is closed. This procedure changes no other mod directory. See [release and contribution policy](RELEASE_POLICY.md) and [third-party notices](../NOTICE.md).
