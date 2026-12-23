# Collection, transfer and recovery guide

## Collect and identify

Choose **Add vehicle**, name it, choose owned/observed/desired, and save. Owned is your manual claim. A permanent local UUID follows that car through renames, model-label changes, allocation changes, exports and imports. A plate may repeat; matching plates or matching name/model labels require explicit duplicate acknowledgment when creating another car. Archive hides a record from the default list while keeping its identity/history. Enable **Include archived** to find it again.

Use notes for acquisition, ownership details and dated sightings. Favorites, custom tags and combined filters organize the collection. Search includes personal names/model labels, catalog manufacturer/model/variant labels, notes, plates and tags. Exact tag matching is case-insensitive. Dashboard totals include archived records; the default list excludes them.

## Garages and catalog variants

Create a personal garage with a unique name, location, notes and numbered capacity. In a manually owned vehicle, choose a garage and explicit slot, or **Find next free slot**, then save. A suggestion is checked again at commit: another writer may have taken that slot. Duplicate reservations and capacity reductions below reserved slots fail atomically. Archived vehicles keep reservations. **Clear allocation** releases the slot when you save. Changing an allocated car to observed/desired also requires clearing its allocation. Archiving a garage preserves existing reservations and prevents new ones.

Create your own catalog models with manufacturer, notes, tags and variant definitions. Each model/variant gets a local UUID. Link a car to the model and optional variant; those links survive renaming. A car's personal model label is independent: **Use catalog name as model label** copies the current model name only when requested. Variants must belong to the chosen model. A referenced variant cannot be removed; archive it instead. Archived models/variants keep existing links and refuse new links. No game catalog or native identifiers are supplied.

Resource panels show capacity/inventory and revision history. A historical garage/model version can be loaded into its form and saved as a new revision if current references/capacity still permit it. Garage names and manufacturer/model pairs are unique case-insensitively, including archived records.

## Loadouts, compare and review

Customization and vehicle loadouts use your own labels and text values. The active definition changes only this ledger. In **Compare configurations**, choose a vehicle and either base customization or a named loadout on each side. A loadout overlays the base settings for comparison; added, removed and changed text values appear in the diff. The offline UI does not apply a configuration to a game. Complete captured definitions can be transferred for separate [in-game review](GAMEPLAY.md#transfer-with-the-offline-app).

Ordinary save checks the current record revision. **Review changes** previews the committed/proposed field differences without writing; **Save reviewed change** rejects a changed file/collection or stale review. Editing the form closes its previous review. If another process edits first, preserve unsaved notes elsewhere, reload and review the current version.

Vehicle history offers two recovery choices: load old data into the editor for further changes, or **Review restoring this version**. Reviewed history recovery validates today's slot/model/reference constraints, creates a backup and writes a new `undo` revision. It never erases the intervening history or takes a slot now occupied by another car. Repeated application of one reviewed change returns the original receipt.

History loads in bounded pages. **Load older revisions** uses sequence cursors so newly arriving edits do not shift older pages. Local history explains application changes; it is not cryptographic proof against someone who can edit the database.

## Export and reviewed import

**Export JSON** downloads committed vehicles, garages, models/variants and claimed origins, including archived records. Unsaved forms are excluded. JSON omits full local history and retry receipts; exact SQLite backups include them.

1. Choose an export and **Preview import**. This writes nothing. Format 1 converts to nullable new vehicle links and empty resources; format 2 includes the whole collector model.
2. New entries default to add; unchanged entries skip. Same-ID data changes show field-level diffs and default to keep local. Choosing use incoming replaces that record's reviewed data while retaining local origin/creation date and advancing its local revision.
3. Possible duplicate vehicles default to skip and show up to five advisory examples. Identity collisions are blocked. A new garage/model with a conflicting unique name is also blocked; correct the source identity/name instead of assuming two UUIDs refer to the same record.
4. Review vehicle **and** garage/catalog choices together. A skipped required garage/model, capacity conflict, wrong-model variant or occupied slot can make a combination invalid. **Validate reviewed choices** checks that complete proposed collection without changing it.
5. **Apply reviewed decisions** verifies freshness again, creates a pre-import backup for changes, then commits every selected resource/vehicle change or none. Missing incoming cars never delete local ones. Retry receipts prevent repeated clicks from duplicating effects. Preview again for a later intentional decision.

New imported entries start local revision 1. Origin fields remain untrusted source claims; local history records the actual importing action, source collection/revision/origin claim and document digest. No imported field grants verified native ownership.

External references use unique `(namespace, profile, save_slot, key)` tuples. They are unverified user data. Plate text or transient handles are insufficient durable identities. The tool never guesses a match or silently re-keys a record.

CLI transfer equivalents (output paths must not already exist):

```sh
python3 -m leonida_garage --data-dir GARAGE export --output collection.json
python3 -m leonida_garage --data-dir OTHER import-preview --input collection.json --output review.json
python3 -m leonida_garage --data-dir OTHER import-check --input collection.json --plan review.json
python3 -m leonida_garage --data-dir OTHER import-apply --input collection.json --plan review.json
```

Inspect every item's status/diff/incoming data. Edit only the `decisions` mapping, using permitted actions. Vehicle decision keys are UUIDs; resource keys are `garage/UUID` or `catalog/UUID`. Changed source files or collection generations require a new preview.

## Back up, diagnose and recover

**Create verified backup**, or `python3 -m leonida_garage --data-dir GARAGE backup`, uses SQLite's backup API, validates complete schema/content/history, flushes and gives the backup a new unique name in `GARAGE/backups`. Important imports, schema upgrades and reviewed undo create backups automatically; routine edits do not. Backups are never automatically pruned. Copy important files to another disk.

```sh
python3 -m leonida_garage doctor --input BACKUP_OR_DATABASE
python3 -m leonida_garage restore --input TRUSTED_BACKUP --into NEW_EMPTY_FOLDER
python3 -m leonida_garage --data-dir NEW_EMPTY_FOLDER status
```

Startup and doctor validate schema/application identity, physical integrity, references/indexes, current records, revision chains and receipt structure. Doctor reads a consistent snapshot without starting the server. A corrupt primary database is refused before editing; cached receipts are checked again before reuse. Restore validates the source before copying it into a new/empty folder, never overwrites an existing database, and leaves the source intact. A schema 1 recovery needs explicit migration before 0.2 can open it. Inspect the recovered collection before retiring the original folder.

If corruption or write failure occurs, stop the server, keep the original database **and** any WAL/SHM files, and check storage/permissions. Do not delete sidecars or copy a live database alone. Restore a trusted SQLite backup to recover exact history. If only a JSON export remains, preview/import it into a fresh directory; its records return, but omitted local history/receipts do not. An existing empty, malformed or unknown-version database is refused without reset.

SQLite uses full synchronous WAL transactions. Recovery depends on the OS/filesystem honoring durability, atomic file creation and hard-link support. A failed write preserves the previous committed state; a failed required backup prevents import/undo writes. A storage failure after a backup/recovery file was created can leave that uniquely named file despite a reported error; verify it with doctor before trusting it. Backups and exports contain unencrypted personal notes.

## Additional CLI operations

`resource-add garage|catalog --input FILE` creates a resource; `resource-edit KIND ID --input FILE --expected-revision N` requires complete data. `add --input FILE` requires a vehicle name; `edit ID --input FILE --expected-revision N` requires complete vehicle data. `dashboard` reports inventory. `query --input FILE` accepts string query options such as `{"tag":"rare","garage":"unallocated","page":"1","page_size":"40"}`.

`compare --input FILE` accepts `left`/`right`, each with `vehicle_id` and nullable `loadout_id`. `change-preview ID --input FILE --expected-revision N --output PLAN`, `undo-preview ID --sequence N --output PLAN`, and `change-apply --plan PLAN` provide reviewed vehicle edits/recovery. `history ID --kind vehicle|garage|catalog --limit 100 --before SEQUENCE` retrieves older revisions. History pages can contain fewer than the requested limit because of the byte budget; continue from the last returned sequence.

All CLI commands return JSON. Validation/storage errors use exit 2. Use `--help` on a command for its exact arguments.
