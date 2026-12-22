"""Explicit, backed-up migration of our own schema 1 sidecar to schema 2."""
import os
from pathlib import Path
import sqlite3

from . import model as m
from .schema import SCHEMA, validate_content
from .store import backup_connection


def upgrade(connection):
    for table in ("resources", "resource_events", "events_vehicle", "resource_events_resource"):
        connection.execute(SCHEMA[table])
    cursor = connection.execute("SELECT id,snapshot FROM vehicles ORDER BY id")
    for identifier, raw in cursor:
        connection.execute("UPDATE vehicles SET snapshot=? WHERE id=?", (m.canonical(m.snapshot(m.strict_json(raw), legacy=True)), identifier))
    cursor = connection.execute("SELECT seq,before_snapshot,after_snapshot FROM events ORDER BY seq")
    for sequence, before, after in cursor:
        connection.execute("UPDATE events SET before_snapshot=?,after_snapshot=? WHERE seq=?",
                           (m.canonical(m.snapshot(m.strict_json(before), legacy=True)) if before else None,
                            m.canonical(m.snapshot(m.strict_json(after), legacy=True)), sequence))
    connection.execute("PRAGMA user_version=2")
    validate_content(connection)


def migrate_directory(directory, apply=False):
    directory = Path(directory).expanduser().absolute()
    path = directory / "garage.sqlite3"
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        m.fail("Migration requires an existing regular Garage sidecar database")
    source = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        source.execute("BEGIN")
        report = validate_content(source, allow_legacy=True)
    finally:
        source.close()
    if report["schema_version"] == 2:
        return {**report, "changed": False, "message": "Already schema 2"}
    if not apply:
        return {**report, "changed": False, "dry_run": True, "target_version": 2,
                "message": "Validated schema 1. migrate --apply creates a backup, then upgrades in one transaction."}
    writer = sqlite3.connect(path, isolation_level=None, timeout=3)
    backup = None
    try:
        writer.execute("PRAGMA synchronous=FULL")
        writer.execute("PRAGMA foreign_keys=ON")
        writer.execute("PRAGMA trusted_schema=OFF")
        writer.execute("BEGIN IMMEDIATE")
        current = validate_content(writer, allow_legacy=True)
        if current["schema_version"] != 1:
            writer.rollback()
            return {**current, "changed": False, "message": "Another process already upgraded this database"}
        reader = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            backup = backup_connection(reader, directory, "pre-migration-v1")
        finally:
            reader.close()
        upgrade(writer)
        writer.commit()
    except BaseException:
        writer.rollback()
        raise
    finally:
        writer.close()
    return {"schema_version": 2, "changed": True, "dry_run": False, "backup_path": backup["path"],
            "message": "Upgraded local sidecar; IDs, revisions, history and source context preserved"}
