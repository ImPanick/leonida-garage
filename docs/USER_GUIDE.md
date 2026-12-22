# Collection and recovery guide

## Add and organize

Choose **Add vehicle**, name it, select owned/observed/desired, and save. Owned means your manual claim. A new vehicle gets a permanent local UUID; changing its name, plate, model, state, notes or preset does not change that identity. Two vehicles can share a plate. Matching plates, or matching names and models, require explicit duplicate review when creating a new record. Distinct cars remain distinct after acknowledgment.

Use notes for acquisition details, last-seen locations/dates and rare-car observations. Tags, favorites and the search/state controls help organize the collection. Archiving hides a record from the default list while retaining its ID, history and external references. Enable **Include archived** to find it again. No hard-delete operation is provided.

Customization uses your own setting labels and text values. Add named vehicle loadouts for different equipment/appearance preferences. An active definition is just your preferred preset in this ledger. Preset UUIDs belong to the vehicle and are preserved through exports. This release covers vehicle loadouts only; player gear and outfits are outside its schema.

Every save commits a transaction. If another tab/process edits the record first, saving an older revision fails; copy any unsaved notes elsewhere, reload, and review the current record. Local history shows each committed before/after snapshot and source. Loading an older version into the form changes nothing until you save it as a new revision. The local history is application-maintained history, not a tamper-proof attestation.

## Export and reviewed import

**Export JSON** downloads committed records, including archived vehicles, durable IDs, source origin claims, settings and presets. Unsaved forms are excluded. A JSON export is portable collection data; it omits the full local audit and import receipt tables. Keep a SQLite backup as well when you want exact local recovery.

1. Choose a Garage export and **Preview import**. Preview never changes the collection.
2. New records default to add. Possible duplicates default to skip and show up to five advisory match examples; search for more if needed. Identical records are skipped. Same-ID changes show a field-level local/incoming diff and default to keep local. Choosing use incoming replaces that vehicle's data as a whole with the reviewed incoming data. It never deletes local vehicles absent from the file.
3. External identity collisions are blocked; the file cannot attach an already-owned scoped reference to another local UUID. Correct the source's mistaken identity manually and preview again. The app does not guess which UUID is authoritative.
4. **Apply reviewed decisions** creates a verified pre-import backup for any vehicle changes, then commits all reviewed changes or none. A stale preview or changed file is rejected. Repeated submission of the same reviewed plan/decisions returns its durable receipt, preventing duplicate changes. Preview again to make a different intentional decision after later edits.

Imported origin fields are retained as source claims, not trusted proof. Local history records the importing collection, source collection, source revision and document digest. Replaced records keep their local origin and creation date and advance the local revision; a new imported vehicle starts local revision 1. No imported field can grant verified native ownership.

Advanced external references use `(namespace, profile, save_slot, key)` as a unique tuple. Enter only a stable reference you understand; uniqueness does not prove its accuracy. Plates and transient entity handles are rejected as reference namespaces. Changing profile or save slot scopes creates a different reference; it does not establish that two cars are the same.

CLI equivalents (output files must not already exist):

```sh
python3 -m leonida_garage --data-dir GARAGE export --output collection.json
python3 -m leonida_garage --data-dir OTHER_GARAGE import-preview --input collection.json --output review.json
```

Inspect `review.json`, especially each item's status, diff and incoming record. Edit only its `decisions` mapping. Allowed choices are listed per item. Then:

```sh
python3 -m leonida_garage --data-dir OTHER_GARAGE import-apply --input collection.json --plan review.json
```

`add --input vehicle.json` accepts a data object with at least `name`; defaults fill the other fields. `edit ID --input data.json --expected-revision N` requires the complete data object from list/export. `history ID` prints source and revision history. All CLI commands return JSON, use exit 2 for validation/storage errors, and preserve prior committed state on failure.

## Backup and recover

**Create verified backup**, or `python3 -m leonida_garage --data-dir GARAGE backup`, uses SQLite's backup API, validates schema/integrity, flushes and atomically names a new backup in `GARAGE/backups`. Each backup has a unique timestamp/name and is never reused. Pre-import backups are automatic; routine individual edits do not create automatic backups. History can recover an earlier individual record. Copy important backups to another disk; the app does not rotate or delete them automatically.

For exact recovery:

1. Stop the server. Keep the original folder, including any `garage.sqlite3-wal`/`-shm` files. Do not reset, delete sidecars, or copy a live database by itself.
2. Choose a trusted Garage-created backup, then run `python3 -m leonida_garage restore --input BACKUP --into NEW_EMPTY_FOLDER`. Restore rejects unsupported/corrupt schemas and occupied destinations. It leaves the source untouched and creates a new database without overwriting any existing database.
3. Run `python3 -m leonida_garage --data-dir NEW_EMPTY_FOLDER status`, then `serve` with that directory. Inspect vehicles, loadouts and history before retiring the old folder.

If a write fails, check disk space, permissions and concurrent processes. The UI reports failure and does not silently replace the database. The database uses full synchronous WAL transactions; recovery still depends on the OS/filesystem honoring durability. A process interrupted before commit leaves the preceding committed data. A failed backup prevents an import from starting its vehicle writes. A backup flush/rename failure can leave a completed uniquely named file even if the operation reports a storage error; inspect integrity before trusting it.

Schema 1 is the only supported database and JSON version. Unknown versions fail without migration/reset. Preserve the original file and use a matching app version. Backups also contain personal notes and are unencrypted.
