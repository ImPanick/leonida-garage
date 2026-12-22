"""Transactional local ledger. No game files or native APIs are accessed."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from . import model as m

APPLICATION_ID = 0x4C474152
SCHEMA_VERSION = 1
SCHEMA = {
    "meta": "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "vehicles": "CREATE TABLE vehicles (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, snapshot TEXT NOT NULL)",
    "external_refs": "CREATE TABLE external_refs (namespace TEXT NOT NULL, profile TEXT NOT NULL, save_slot TEXT NOT NULL, external_key TEXT NOT NULL, vehicle_id TEXT NOT NULL REFERENCES vehicles(id), PRIMARY KEY(namespace, profile, save_slot, external_key))",
    "events": "CREATE TABLE events (seq INTEGER PRIMARY KEY AUTOINCREMENT, vehicle_id TEXT NOT NULL REFERENCES vehicles(id), action TEXT NOT NULL, at TEXT NOT NULL, context TEXT NOT NULL, before_snapshot TEXT, after_snapshot TEXT NOT NULL)",
    "receipts": "CREATE TABLE receipts (receipt_key TEXT PRIMARY KEY, at TEXT NOT NULL, result TEXT NOT NULL)",
}


def sync_directory(directory):
    if os.name == "posix":
        descriptor = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def validate_schema(conn):
    conn.execute("PRAGMA trusted_schema=OFF")
    if conn.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
        raise m.GarageError("Not a Leonida Garage database", "database_format")
    if conn.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        raise m.GarageError("Unsupported database schema; keep the original and use a matching app version", "database_version")
    actual = dict(conn.execute("SELECT name, sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'"))
    normalize = lambda val: " ".join(val.split()) if val else ""
    if {key: normalize(val) for key, val in actual.items()} != {key: normalize(val) for key, val in SCHEMA.items()}:
        raise m.GarageError("Database schema differs from the supported schema", "database_format")


def candidates(payload, records, exclude=None, limit=5):
    """Return a bounded set of examples, never an exhaustive identity decision."""
    def norm(value):
        return value.strip().casefold()
    output = []
    for record in records:
        if record["id"] == exclude:
            continue
        other = record["data"]
        same_plate = bool(payload["plate"]) and norm(payload["plate"]) == norm(other["plate"])
        same_model = bool(payload["model"]) and norm(payload["model"]) == norm(other["model"])
        same_name = norm(payload["name"]) == norm(other["name"])
        if same_plate or (same_model and same_name):
            output.append({"id": record["id"], "name": other["name"],
                           "reason": "matching plate (not an identity)" if same_plate else "matching name and model"})
            if len(output) >= limit:
                break
    return output


class Store:
    def __init__(self, data_dir):
        self.directory = Path(data_dir).expanduser().absolute()
        if self.directory.is_symlink():
            raise m.GarageError("Data directory must not be a symlink")
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.directory / "garage.sqlite3"
        if self.path.is_symlink():
            raise m.GarageError("Database must not be a symlink")
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                tables = conn.execute("SELECT name FROM sqlite_master").fetchall()
                if not tables and conn.execute("PRAGMA application_id").fetchone()[0] == 0:
                    for sql in SCHEMA.values():
                        conn.execute(sql)
                    conn.executemany("INSERT INTO meta VALUES (?,?)", [("collection_id", m.new_id()), ("generation", "0")])
                    conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                validate_schema(conn)
                self.metadata(conn)
                conn.commit()
                conn.execute("PRAGMA journal_mode=WAL")
            except BaseException:
                conn.rollback()
                raise
        if os.name == "posix":
            os.chmod(self.path, 0o600)

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=3, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA trusted_schema=OFF")
        try:
            yield conn
        except sqlite3.OperationalError as exc:
            raise m.GarageError("Storage operation failed; keep the database and check disk space, permissions or another writer",
                                "storage_error", 503) from exc
        finally:
            conn.close()

    @contextmanager
    def write(self):
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.commit()
            except BaseException:
                conn.rollback()
                raise

    @staticmethod
    def metadata(conn):
        meta = dict(conn.execute("SELECT key, value FROM meta"))
        if set(meta) != {"collection_id", "generation"}:
            m.fail("Invalid database metadata; keep the original database")
        try:
            generation = int(meta["generation"])
        except (ValueError, TypeError):
            m.fail("Invalid database generation")
        return {"collection_id": m.uid(meta["collection_id"]), "generation": m.integer(generation, "generation", 0)}

    @staticmethod
    def records(conn):
        return [json.loads(row[0]) for row in conn.execute("SELECT snapshot FROM vehicles ORDER BY id")]

    @staticmethod
    def get_record(conn, identifier):
        row = conn.execute("SELECT snapshot FROM vehicles WHERE id=?", (m.uid(identifier),)).fetchone()
        if row is None:
            raise m.GarageError("Vehicle not found", "not_found", 404)
        return json.loads(row[0])

    def list(self):
        with self.connection() as conn:
            conn.execute("BEGIN")
            return {**self.metadata(conn), "vehicles": self.records(conn), "ownership_basis": "manual catalog claim"}

    def status(self):
        with self.connection() as conn:
            conn.execute("BEGIN")
            integrity = [row[0] for row in conn.execute("PRAGMA integrity_check")]
            return {**self.metadata(conn), "path": str(self.path), "schema_version": SCHEMA_VERSION,
                    "vehicles": conn.execute("SELECT count(*) FROM vehicles").fetchone()[0],
                    "integrity": integrity, "native_support": False}

    @staticmethod
    def bump(conn):
        conn.execute("UPDATE meta SET value=CAST(value AS INTEGER)+1 WHERE key='generation'")

    @staticmethod
    def assert_references(conn, records):
        final = {record["id"]: record for record in Store.records(conn)}
        final.update({record["id"]: record for record in records})
        seen = {}
        for record in final.values():
            for ref in record["data"]["external_refs"]:
                key = m.ref_key(ref)
                if key in seen:
                    raise m.GarageError("External identity already belongs to another vehicle", "duplicate_identity", 409,
                                        {"vehicle_ids": [seen[key], record["id"]]})
                seen[key] = record["id"]

    @staticmethod
    def assert_capacity(conn, records):
        final = {record["id"]: record for record in Store.records(conn)}
        final.update({record["id"]: record for record in records})
        if len(final) > m.MAX_VEHICLES:
            m.fail(f"Collection limit is {m.MAX_VEHICLES} vehicles")
        if len(m.canonical(list(final.values())).encode("utf-8")) > m.MAX_COLLECTION_BYTES:
            m.fail("Collection exceeds the 2 MiB compact vehicle-data limit; reduce notes/settings or use another data directory")

    @staticmethod
    def put(conn, before, after, action, context):
        conn.execute("INSERT INTO vehicles VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, snapshot=excluded.snapshot",
                     (after["id"], after["revision"], m.canonical(after)))
        conn.execute("INSERT INTO events(vehicle_id,action,at,context,before_snapshot,after_snapshot) VALUES (?,?,?,?,?,?)",
                     (after["id"], action, m.now(), m.canonical(context), m.canonical(before) if before else None, m.canonical(after)))

    @staticmethod
    def index_references(conn, records):
        for record in records:
            conn.execute("DELETE FROM external_refs WHERE vehicle_id=?", (record["id"],))
        for record in records:
            for ref in record["data"]["external_refs"]:
                conn.execute("INSERT INTO external_refs VALUES (?,?,?,?,?)", (*m.ref_key(ref), record["id"]))

    def create(self, payload, acknowledge_duplicates=False):
        payload = m.data(payload)
        if type(acknowledge_duplicates) is not bool:
            m.fail("acknowledge_duplicates must be boolean")
        with self.write() as conn:
            records = self.records(conn)
            if len(records) >= m.MAX_VEHICLES:
                m.fail(f"Collection limit is {m.MAX_VEHICLES} vehicles")
            possible = candidates(payload, records)
            if possible and not acknowledge_duplicates:
                raise m.GarageError("Review possible duplicates, then acknowledge to create a distinct vehicle",
                                    "duplicate_candidate", 409, possible)
            identifier, at = m.new_id(), m.now()
            record = {"id": identifier, "revision": 1, "created_at": at, "updated_at": at,
                      "origin": {"kind": "manual", "collection_id": self.metadata(conn)["collection_id"], "vehicle_id": identifier},
                      "data": payload}
            self.assert_references(conn, [record])
            self.assert_capacity(conn, [record])
            self.put(conn, None, record, "create", {"kind": "manual", "duplicate_acknowledged": acknowledge_duplicates})
            self.index_references(conn, [record])
            self.bump(conn)
            return record

    def update(self, identifier, payload, expected_revision):
        payload = m.data(payload, complete=True)
        m.integer(expected_revision, "expected_revision")
        with self.write() as conn:
            before = self.get_record(conn, identifier)
            if before["revision"] != expected_revision:
                raise m.GarageError("Vehicle changed; reload before saving", "stale_revision", 409)
            if before["data"] == payload:
                return before
            record = {**before, "revision": before["revision"] + 1, "updated_at": m.now(), "data": payload}
            self.assert_references(conn, [record])
            self.assert_capacity(conn, [record])
            self.put(conn, before, record, "edit", {"kind": "manual"})
            self.index_references(conn, [record])
            self.bump(conn)
            return record

    def history(self, identifier):
        with self.connection() as conn:
            self.get_record(conn, identifier)
            return [{"sequence": row["seq"], "action": row["action"], "at": row["at"],
                     "context": json.loads(row["context"]),
                     "before": json.loads(row["before_snapshot"]) if row["before_snapshot"] else None,
                     "after": json.loads(row["after_snapshot"])}
                    for row in conn.execute("SELECT * FROM events WHERE vehicle_id=? ORDER BY seq DESC", (identifier,))]

    def export(self):
        value = self.list()
        return {"format": "leonida-garage", "version": 1, "collection_id": value["collection_id"],
                "exported_at": m.now(), "vehicles": value["vehicles"]}

    def backup(self):
        target_dir = self.directory / "backups"
        target_dir.mkdir(mode=0o700, exist_ok=True)
        if target_dir.is_symlink():
            m.fail("Backup directory must not be a symlink")
        target = target_dir / ("garage-" + m.now().replace(":", "-") + "-" + m.new_id()[:8] + ".sqlite3")
        fd, temp = tempfile.mkstemp(prefix=".backup-", dir=target_dir)
        os.close(fd)
        try:
            with self.connection() as source, sqlite3.connect(temp) as destination:
                source.backup(destination)
                validate_schema(destination)
                if destination.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise m.GarageError("Backup integrity check failed", "backup_failed", 503)
            with open(temp, "rb") as handle:
                os.fsync(handle.fileno())
            os.replace(temp, target)
            sync_directory(target_dir)
            return {"path": str(target), "integrity": "ok", "restore": "Restore into a new empty directory; keep the original"}
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    @staticmethod
    def restore(backup_path, destination):
        source_path = Path(backup_path).expanduser().absolute()
        target_dir = Path(destination).expanduser().absolute()
        if source_path.is_symlink() or not source_path.is_file():
            m.fail("Choose a regular trusted Garage backup")
        if target_dir.exists() and (target_dir.is_symlink() or any(target_dir.iterdir())):
            m.fail("Restore destination must be a new or empty directory")
        source = sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)
        try:
            validate_schema(source)
            if [row[0] for row in source.execute("PRAGMA integrity_check")] != ["ok"]:
                m.fail("Backup is corrupt; original left untouched")
            # Parse every record before any destination write. Only exact app schemas pass.
            records = []
            for identifier, revision, raw in source.execute("SELECT id, revision, snapshot FROM vehicles"):
                record = m.snapshot(json.loads(raw))
                if record["id"] != identifier or record["revision"] != revision:
                    m.fail("Backup identity/revision index does not match its records")
                records.append(record)
            if len(records) > m.MAX_VEHICLES:
                m.fail("Backup exceeds supported collection size")
            Store.metadata(source)
            Store.assert_references(source, records)
            Store.assert_capacity(source, records)
            expected_refs = {(*m.ref_key(ref), record["id"]) for record in records for ref in record["data"]["external_refs"]}
            if set(source.execute("SELECT * FROM external_refs")) != expected_refs:
                m.fail("Backup reference index is inconsistent")
            if source.execute("PRAGMA foreign_key_check").fetchall():
                m.fail("Backup has broken references")
            latest = {}
            for identifier, action, at, context, before_raw, after_raw in source.execute(
                    "SELECT vehicle_id,action,at,context,before_snapshot,after_snapshot FROM events ORDER BY seq"):
                if action not in ("create", "edit", "import"):
                    m.fail("Backup has an unsupported history action")
                m.timestamp(at)
                if not isinstance(m.strict_json(context), dict):
                    m.fail("Backup has invalid history context")
                after = m.snapshot(m.strict_json(after_raw))
                before = m.snapshot(m.strict_json(before_raw)) if before_raw is not None else None
                if after["id"] != identifier or (before and before["id"] != identifier):
                    m.fail("Backup has inconsistent history identity")
                if latest.get(identifier) != before:
                    m.fail("Backup history chain is inconsistent")
                latest[identifier] = after
            if latest != {record["id"]: record for record in records}:
                m.fail("Backup history does not match its current records")
            for (receipt_raw,) in source.execute("SELECT result FROM receipts"):
                receipt = m.strict_json(receipt_raw)
                if not isinstance(receipt, dict) or not {"receipt", "file_digest", "added", "updated", "skipped"} <= set(receipt):
                    m.fail("Backup has an invalid import receipt")
            target_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix=".restore-", dir=target_dir)
            os.close(fd)
            try:
                with sqlite3.connect(temporary) as target:
                    source.backup(target)
                with open(temporary, "rb") as handle:
                    os.fsync(handle.fileno())
                # Hard-link without replacement prevents a race from overwriting another database.
                os.link(temporary, target_dir / "garage.sqlite3")
                os.unlink(temporary)
                sync_directory(target_dir)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        except (sqlite3.DatabaseError, ValueError, KeyError) as exc:
            raise m.GarageError("Invalid/corrupt Garage backup; original left untouched", "backup_invalid") from exc
        finally:
            source.close()
        return {"path": str(target_dir / "garage.sqlite3"), "integrity": "ok", "source_untouched": True}
