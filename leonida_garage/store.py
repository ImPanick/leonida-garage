"""Transactional local ledger. No game files or native APIs are accessed."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from . import model as m

from .schema import APPLICATION_ID, SCHEMA_VERSION, SCHEMA, validate_schema, validate_content
from .collector import validate_collection
HISTORY_BUDGET = 2 * 1024 * 1024


def sync_directory(directory):
    if os.name == "posix":
        descriptor = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)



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
        existed = self.path.exists()
        with self.connection() as conn:
            conn.execute("BEGIN" if existed else "BEGIN IMMEDIATE")
            try:
                tables = conn.execute("SELECT name FROM sqlite_master").fetchall()
                if not tables and conn.execute("PRAGMA application_id").fetchone()[0] == 0:
                    if existed:
                        raise m.GarageError("Existing empty/uninitialized database was not reset; restore a backup into a fresh folder", "corrupt_data", 503)
                    for sql in SCHEMA.values():
                        conn.execute(sql)
                    conn.executemany("INSERT INTO meta VALUES (?,?)", [("collection_id", m.new_id()), ("generation", "0")])
                    conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                validate_schema(conn)
                self.metadata(conn)
                validate_content(conn)
                conn.commit()
                conn.execute("PRAGMA journal_mode=WAL")
            except BaseException:
                conn.rollback()
                raise
        if os.name == "posix":
            os.chmod(self.path, 0o600)

    @contextmanager
    def connection(self):
        conn = None
        try:
            conn = sqlite3.connect(self.path, timeout=3, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("PRAGMA trusted_schema=OFF")
            yield conn
        except sqlite3.OperationalError as exc:
            raise m.GarageError("Storage operation failed; keep the database and check disk space, permissions or another writer",
                                "storage_error", 503) from exc
        finally:
            if conn is not None: conn.close()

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
        try:
            return [m.snapshot(m.strict_json(row[0])) for row in conn.execute("SELECT snapshot FROM vehicles ORDER BY id")]
        except m.GarageError as exc:
            raise m.GarageError("Stored vehicle data is invalid; use doctor and restore a trusted backup", "corrupt_data", 503) from exc

    @staticmethod
    def get_record(conn, identifier):
        row = conn.execute("SELECT snapshot FROM vehicles WHERE id=?", (m.uid(identifier),)).fetchone()
        if row is None:
            raise m.GarageError("Vehicle not found", "not_found", 404)
        return m.snapshot(m.strict_json(row[0]))

    @staticmethod
    def resources(conn, kind):
        if not isinstance(kind, str) or kind not in m.RESOURCE_LIMITS: m.fail("Unknown resource kind")
        return [m.resource_snapshot(kind, m.strict_json(row[0])) for row in conn.execute("SELECT snapshot FROM resources WHERE kind=? ORDER BY id", (kind,))]

    @staticmethod
    def get_resource(conn, kind, identifier):
        if not isinstance(kind, str) or kind not in m.RESOURCE_LIMITS: m.fail("Unknown resource kind")
        row = conn.execute("SELECT snapshot FROM resources WHERE kind=? AND id=?", (kind, m.uid(identifier))).fetchone()
        if row is None: raise m.GarageError("Garage/catalog record not found", "not_found", 404)
        return m.resource_snapshot(kind, m.strict_json(row[0]))

    def list(self):
        with self.connection() as conn:
            conn.execute("BEGIN")
            return {**self.metadata(conn), "vehicles": self.records(conn), "garages": self.resources(conn, "garage"),
                    "catalog": self.resources(conn, "catalog"), "ownership_basis": "manual catalog claim"}

    def status(self):
        with self.connection() as conn:
            conn.execute("BEGIN")
            health = validate_content(conn)
            return {**self.metadata(conn), "path": str(self.path), "schema_version": SCHEMA_VERSION,
                    **health, "native_support": False}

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
    def assert_capacity(conn, records, resources=()):
        current = Store.records(conn)
        final = {record["id"]: record for record in current}
        final.update({record["id"]: record for record in records})
        grouped = {kind: {r["id"]: r for r in Store.resources(conn, kind)} for kind in m.RESOURCE_LIMITS}
        for kind, record in resources: grouped[kind][record["id"]] = record
        validate_collection(list(final.values()), list(grouped["garage"].values()), list(grouped["catalog"].values()),
                            before={r["id"]: r for r in current})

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

    @staticmethod
    def put_resource(conn, kind, before, after, action, context):
        conn.execute("INSERT INTO resources VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, snapshot=excluded.snapshot",
                     (after["id"], kind, after["revision"], m.canonical(after)))
        conn.execute("INSERT INTO resource_events(resource_id,action,at,context,before_snapshot,after_snapshot) VALUES (?,?,?,?,?,?)",
                     (after["id"], action, m.now(), m.canonical(context), m.canonical(before) if before else None, m.canonical(after)))

    def create_resource(self, kind, payload):
        payload = m.resource_data(kind, payload)
        with self.write() as conn:
            identifier, at = m.new_id(), m.now()
            record = {"id": identifier, "revision": 1, "created_at": at, "updated_at": at,
                      "origin": {"kind": "manual", "collection_id": self.metadata(conn)["collection_id"], "record_id": identifier}, "data": payload}
            self.assert_capacity(conn, [], [(kind, record)])
            self.put_resource(conn, kind, None, record, "create", {"kind": "manual"})
            self.bump(conn)
            return record

    def update_resource(self, kind, identifier, payload, expected_revision):
        payload = m.resource_data(kind, payload, complete=True)
        m.integer(expected_revision, "expected_revision")
        with self.write() as conn:
            before = self.get_resource(conn, kind, identifier)
            if before["revision"] != expected_revision:
                raise m.GarageError("Garage/catalog record changed; reload before saving", "stale_revision", 409)
            if before["data"] == payload: return before
            after = {**before, "revision": before["revision"] + 1, "updated_at": m.now(), "data": payload}
            self.assert_capacity(conn, [], [(kind, after)])
            self.put_resource(conn, kind, before, after, "edit", {"kind": "manual"})
            self.bump(conn)
            return after

    def history(self, identifier, limit=100, offset=0, kind="vehicle", before_sequence=None):
        m.integer(limit, "history limit", 1, 1000); m.integer(offset, "history offset", 0)
        if before_sequence is not None: m.integer(before_sequence, "history cursor")
        with self.connection() as conn:
            if kind == "vehicle":
                self.get_record(conn, identifier)
                table, column = "events", "vehicle_id"
            else:
                self.get_resource(conn, kind, identifier)
                table, column = "resource_events", "resource_id"
            result, used = [], 0
            parser = m.snapshot if kind == "vehicle" else lambda value: m.resource_snapshot(kind, value)
            for row in conn.execute(f"SELECT * FROM {table} WHERE {column}=? AND seq<? ORDER BY seq DESC LIMIT ? OFFSET ?", (identifier, before_sequence or 2**63-1, limit, offset)):
                size = sum(len((row[key] or "").encode()) for key in ("context", "before_snapshot", "after_snapshot"))
                if result and used + size > HISTORY_BUDGET: break
                result.append({"sequence": row["seq"], "action": row["action"], "at": row["at"], "context": m.strict_json(row["context"]),
                               "before": parser(m.strict_json(row["before_snapshot"])) if row["before_snapshot"] else None,
                               "after": parser(m.strict_json(row["after_snapshot"]))})
                used += size
            return result

    def export(self):
        value = self.list()
        return {"format": "leonida-garage", "version": 2, "collection_id": value["collection_id"],
                "exported_at": m.now(), "vehicles": value["vehicles"], "garages": value["garages"], "catalog": value["catalog"]}

    def backup(self):
        with self.connection() as source:
            return backup_connection(source, self.directory)

    @staticmethod
    def inspect_file(path):
        source_path = Path(path).expanduser().absolute()
        if source_path.is_symlink() or not source_path.is_file():
            m.fail("Choose a regular Garage database or backup")
        source = sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)
        try:
            source.execute("BEGIN")
            return {**validate_content(source, allow_legacy=True), "path": str(source_path), "read_only": True}
        except (sqlite3.DatabaseError, ValueError, KeyError, TypeError) as exc:
            raise m.GarageError("Invalid/corrupt Garage database; original left untouched", "backup_invalid") from exc
        finally:
            source.close()

    @staticmethod
    def restore(backup_path, destination):
        source_path = Path(backup_path).expanduser().absolute()
        target_dir = Path(destination).expanduser().absolute()
        Store.inspect_file(source_path)
        if target_dir.exists() and (target_dir.is_symlink() or not target_dir.is_dir() or any(target_dir.iterdir())):
            m.fail("Restore destination must be a new or empty directory")
        source = sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)
        try:
            # Validate again within the read snapshot used for the copy.
            source.execute("BEGIN")
            report = validate_content(source, allow_legacy=True)
            target_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix=".restore-", dir=target_dir)
            os.close(fd)
            try:
                with sqlite3.connect(temporary) as target:
                    source.backup(target)
                with open(temporary, "rb") as handle:
                    os.fsync(handle.fileno())
                os.link(temporary, target_dir / "garage.sqlite3")
                os.unlink(temporary)
                sync_directory(target_dir)
            finally:
                if os.path.exists(temporary): os.unlink(temporary)
        finally:
            source.close()
        return {"path": str(target_dir / "garage.sqlite3"), "integrity": "ok", "source_untouched": True,
                "schema_version": report["schema_version"], "migration_required": report["schema_version"] == 1}


def backup_connection(source, directory, label="garage"):
    target_dir = Path(directory) / "backups"
    target_dir.mkdir(mode=0o700, exist_ok=True)
    if target_dir.is_symlink(): m.fail("Backup directory must not be a symlink")
    target = target_dir / (label + "-" + m.now().replace(":", "-") + "-" + m.new_id()[:8] + ".sqlite3")
    fd, temporary = tempfile.mkstemp(prefix=".backup-", dir=target_dir)
    os.close(fd)
    try:
        with sqlite3.connect(temporary) as destination:
            source.backup(destination)
            validate_content(destination, allow_legacy=True)
        with open(temporary, "rb") as handle: os.fsync(handle.fileno())
        os.link(temporary, target)
        os.unlink(temporary)
        sync_directory(target_dir)
        return {"path": str(target), "integrity": "ok", "restore": "Restore into a new empty directory; keep the original"}
    finally:
        if os.path.exists(temporary): os.unlink(temporary)
