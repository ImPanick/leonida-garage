"""Exact supported schemas and full read-only validation of recovery sources."""
import re
from . import model as m
from .collector import validate_collection

APPLICATION_ID = 0x4C474152
SCHEMA_VERSION = 2
LEGACY_SCHEMA = {
    "meta": "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "vehicles": "CREATE TABLE vehicles (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, snapshot TEXT NOT NULL)",
    "external_refs": "CREATE TABLE external_refs (namespace TEXT NOT NULL, profile TEXT NOT NULL, save_slot TEXT NOT NULL, external_key TEXT NOT NULL, vehicle_id TEXT NOT NULL REFERENCES vehicles(id), PRIMARY KEY(namespace, profile, save_slot, external_key))",
    "events": "CREATE TABLE events (seq INTEGER PRIMARY KEY AUTOINCREMENT, vehicle_id TEXT NOT NULL REFERENCES vehicles(id), action TEXT NOT NULL, at TEXT NOT NULL, context TEXT NOT NULL, before_snapshot TEXT, after_snapshot TEXT NOT NULL)",
    "receipts": "CREATE TABLE receipts (receipt_key TEXT PRIMARY KEY, at TEXT NOT NULL, result TEXT NOT NULL)",
}
SCHEMA = {**LEGACY_SCHEMA,
    "resources": "CREATE TABLE resources (id TEXT PRIMARY KEY, kind TEXT NOT NULL, revision INTEGER NOT NULL, snapshot TEXT NOT NULL)",
    "resource_events": "CREATE TABLE resource_events (seq INTEGER PRIMARY KEY AUTOINCREMENT, resource_id TEXT NOT NULL REFERENCES resources(id), action TEXT NOT NULL, at TEXT NOT NULL, context TEXT NOT NULL, before_snapshot TEXT, after_snapshot TEXT NOT NULL)",
    "events_vehicle": "CREATE INDEX events_vehicle ON events(vehicle_id, seq)",
    "resource_events_resource": "CREATE INDEX resource_events_resource ON resource_events(resource_id, seq)",
}


def validate_schema(conn, allow_legacy=False):
    conn.execute("PRAGMA trusted_schema=OFF")
    if conn.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
        raise m.GarageError("Not a Leonida Garage database", "database_format")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version == 1 and not allow_legacy:
        raise m.GarageError("Schema 1 needs explicit migration: run migrate for a dry run, then migrate --apply", "migration_required", 409)
    if version not in ((1, 2) if allow_legacy else (2,)):
        raise m.GarageError("Unsupported database version; keep the original and use a matching app", "database_version")
    actual = dict(conn.execute("SELECT name, sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'"))
    normalize = lambda value: " ".join(value.split()) if value else ""
    expected = LEGACY_SCHEMA if version == 1 else SCHEMA
    if {k: normalize(v) for k, v in actual.items()} != {k: normalize(v) for k, v in expected.items()}:
        raise m.GarageError("Database schema differs from the supported schema", "database_format")
    return version


def validate_content(conn, allow_legacy=False):
    version = validate_schema(conn, allow_legacy)
    if [row[0] for row in conn.execute("PRAGMA integrity_check")] != ["ok"]:
        m.fail("Database integrity check failed; restore a trusted backup into a fresh directory")
    meta = dict(conn.execute("SELECT key,value FROM meta"))
    if set(meta) != {"collection_id", "generation"}: m.fail("Invalid database metadata")
    m.uid(meta["collection_id"])
    try: m.integer(int(meta["generation"]), "generation", 0)
    except (TypeError, ValueError): m.fail("Invalid database generation")
    vehicles, resources, kinds = [], [], {}
    for identifier, revision, raw in conn.execute("SELECT id,revision,snapshot FROM vehicles"):
        record = m.snapshot(m.strict_json(raw), legacy=version == 1)
        if record["id"] != identifier or record["revision"] != revision: m.fail("Vehicle index differs from its snapshot")
        vehicles.append(record)
    if version == 2:
        for identifier, kind, revision, raw in conn.execute("SELECT id,kind,revision,snapshot FROM resources"):
            record = m.resource_snapshot(kind, m.strict_json(raw))
            if record["id"] != identifier or record["revision"] != revision: m.fail("Resource index differs from its snapshot")
            resources.append(record); kinds[identifier] = kind
    validate_collection(vehicles, [r for r in resources if kinds[r["id"]] == "garage"], [r for r in resources if kinds[r["id"]] == "catalog"])
    expected_refs = {(*m.ref_key(ref), r["id"]) for r in vehicles for ref in r["data"]["external_refs"]}
    if {tuple(row) for row in conn.execute("SELECT * FROM external_refs")} != expected_refs: m.fail("External identity index is inconsistent")
    if conn.execute("PRAGMA foreign_key_check").fetchall(): m.fail("Database contains broken foreign keys")
    def history(table, column, records, parser):
        latest = {}
        for identifier, action, at, context, before_raw, after_raw in conn.execute(f"SELECT {column},action,at,context,before_snapshot,after_snapshot FROM {table} ORDER BY seq"):
            if action not in ("create", "edit", "import", "undo"): m.fail("Unsupported history action")
            m.timestamp(at)
            if not isinstance(m.strict_json(context), dict): m.fail("Invalid history context")
            before = parser(identifier, m.strict_json(before_raw)) if before_raw is not None else None
            after = parser(identifier, m.strict_json(after_raw))
            if after["id"] != identifier or (before and before["id"] != identifier): m.fail("History identity is inconsistent")
            if latest.get(identifier) != before: m.fail("History chain is inconsistent")
            if after["revision"] != (before["revision"] + 1 if before else 1): m.fail("History revisions are inconsistent")
            latest[identifier] = after
        if latest != {r["id"]: r for r in records}: m.fail("History differs from current snapshots")
    history("events", "vehicle_id", vehicles, lambda _, raw: m.snapshot(raw, legacy=version == 1))
    if version == 2:
        history("resource_events", "resource_id", resources, lambda identifier, raw: m.resource_snapshot(kinds[identifier], raw))
    for key, raw in conn.execute("SELECT receipt_key,result FROM receipts"):
        validate_receipt(raw, key)
    return {"schema_version": version, "vehicles": len(vehicles), "resources": len(resources), "integrity": ["ok"]}


def validate_receipt(raw, key):
    receipt = m.strict_json(raw)
    if not isinstance(receipt, dict) or receipt.get("receipt") != key or not re.fullmatch("[a-f0-9]{64}", key): m.fail("Invalid review/import receipt")
    if type(receipt.get("replayed")) is not bool: m.fail("Invalid receipt replay flag")
    if receipt.get("type") == "change":
        m.snapshot(receipt.get("vehicle"))
        if type(receipt.get("changed")) is not bool: m.fail("Invalid change receipt")
    else:
        if not {"file_digest", "added", "updated", "skipped"} <= set(receipt): m.fail("Invalid import receipt")
        if not isinstance(receipt["file_digest"], str) or not re.fullmatch("[a-f0-9]{64}", receipt["file_digest"]): m.fail("Invalid receipt document digest")
        for field in ("added", "updated", "skipped", "resources_added", "resources_updated"):
            if field in receipt: m.integer(receipt[field], "receipt count", 0)
    return receipt
