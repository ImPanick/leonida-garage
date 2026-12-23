"""Run with python3 -m leonida_garage; no runtime dependencies."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from . import __version__, model as m, transfers, reviews, collector, gameplay
from .adapters import preview_observations, review_observations
from .migration import migrate_directory
from .store import Store
from .web import create_server


def read_json(path, maximum=m.MAX_BYTES):
    with open(path, "rb") as handle:
        raw = handle.read(maximum + 1)
        if len(raw) > maximum:
            m.fail("JSON file exceeds its size limit")
        return m.strict_json(raw, maximum=maximum)


def write_new(path, value):
    """Never overwrite an existing export or plan."""
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(m.canonical(value))
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def parser():
    result = argparse.ArgumentParser(description="Leonida Garage — offline vehicle collection and loadout ledger")
    result.add_argument("--version", action="version", version=__version__)
    result.add_argument("--data-dir", default=os.environ.get("LEONIDA_GARAGE_DATA", str(Path.home() / ".local/share/leonida-garage")),
                        help="Independent sidecar folder (or LEONIDA_GARAGE_DATA)")
    sub = result.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    sub.add_parser("status")
    sub.add_parser("list")
    sub.add_parser("dashboard")
    migrate = sub.add_parser("migrate")
    migrate.add_argument("--apply", action="store_true")
    doctor = sub.add_parser("doctor")
    doctor.add_argument("--input", required=True, help="Read-only inspection of a database/backup, including schema 1")
    resource = sub.add_parser("resource-add")
    resource.add_argument("kind", choices=("garage", "catalog"))
    resource.add_argument("--input", required=True)
    resource_edit = sub.add_parser("resource-edit")
    resource_edit.add_argument("kind", choices=("garage", "catalog"))
    resource_edit.add_argument("id")
    resource_edit.add_argument("--input", required=True)
    resource_edit.add_argument("--expected-revision", type=int, required=True)
    query = sub.add_parser("query")
    query.add_argument("--input", required=True, help="JSON object of string query options")
    compare = sub.add_parser("compare")
    compare.add_argument("--input", required=True, help="JSON left/right vehicle_id/loadout_id selections")
    change = sub.add_parser("change-preview")
    change.add_argument("id")
    change.add_argument("--input", required=True)
    change.add_argument("--expected-revision", required=True, type=int)
    change.add_argument("--output", required=True)
    undo = sub.add_parser("undo-preview")
    undo.add_argument("id")
    undo.add_argument("--sequence", required=True, type=int)
    undo.add_argument("--output", required=True)
    commit = sub.add_parser("change-apply")
    commit.add_argument("--plan", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    create = sub.add_parser("add")
    create.add_argument("--input", required=True, help="JSON object containing vehicle data; name is required")
    create.add_argument("--acknowledge-duplicates", action="store_true")
    update = sub.add_parser("edit")
    update.add_argument("id")
    update.add_argument("--input", required=True, help="Complete data object from list/export")
    update.add_argument("--expected-revision", required=True, type=int)
    history = sub.add_parser("history")
    history.add_argument("id")
    history.add_argument("--kind", choices=("vehicle", "garage", "catalog"), default="vehicle")
    history.add_argument("--limit", type=int, default=100)
    history.add_argument("--offset", type=int, default=0)
    history.add_argument("--before", type=int, help="Return sequences older than this cursor")
    export = sub.add_parser("export")
    export.add_argument("--output", required=True)
    preview = sub.add_parser("import-preview")
    preview.add_argument("--input", required=True)
    preview.add_argument("--output", required=True, help="Reviewable plan with editable decisions")
    apply = sub.add_parser("import-apply")
    apply.add_argument("--input", required=True)
    apply.add_argument("--plan", required=True)
    check = sub.add_parser("import-check")
    check.add_argument("--input", required=True)
    check.add_argument("--plan", required=True)
    sub.add_parser("backup")
    restore = sub.add_parser("restore")
    restore.add_argument("--input", required=True, help="Trusted app-created SQLite backup")
    restore.add_argument("--into", required=True, help="New or empty data directory")
    adapter = sub.add_parser("adapter-preview")
    adapter.add_argument("--input", required=True)
    adapter_review = sub.add_parser("adapter-review")
    adapter_review.add_argument("--input", required=True)
    adapter_review.add_argument("--plan", required=True, help="Preview JSON containing token/decisions")
    adapter_review.add_argument("--output", required=True)
    for name in ("game-import-preview", "game-import-apply", "game-import-check"):
        game = sub.add_parser(name, help="Review/import a ViceHook sidecar export; no game access")
        game.add_argument("--input", required=True)
        game.add_argument("--output" if name == "game-import-preview" else "--plan", required=True)
    game_export = sub.add_parser("game-export", help="Export complete captured part definitions for in-game review")
    game_export.add_argument("--output", required=True)
    game_export.add_argument("--vehicle-id", action="append", help="Select a captured record UUID; repeat to select several")
    return result


def main(argv=None):
    if os.name == "posix":
        os.umask(0o077)
    args = parser().parse_args(argv)
    try:
        if args.command == "restore":
            result = Store.restore(args.input, args.into)
        elif args.command == "doctor":
            result = Store.inspect_file(args.input)
        elif args.command == "migrate":
            result = migrate_directory(args.data_dir, args.apply)
        else:
            store = Store(args.data_dir)
            if args.command in {"init", "status"}:
                result = store.status()
            elif args.command == "list":
                result = store.list()
            elif args.command == "dashboard":
                result = collector.dashboard(store.list())
            elif args.command == "resource-add":
                result = store.create_resource(args.kind, read_json(args.input))
            elif args.command == "resource-edit":
                result = store.update_resource(args.kind, args.id, read_json(args.input), args.expected_revision)
            elif args.command == "query":
                result = collector.query(store.list(), read_json(args.input))
            elif args.command == "compare":
                selections = read_json(args.input)
                m.object_keys(selections, {"left", "right"}, {"left", "right"})
                result = collector.compare(store.list(), selections["left"], selections["right"])
            elif args.command in ("change-preview", "undo-preview"):
                plan = reviews.preview(store, args.id, read_json(args.input), args.expected_revision) if args.command == "change-preview" else reviews.preview(store, args.id, action="undo", source_sequence=args.sequence)
                write_new(args.output, plan)
                result = {"path": str(Path(args.output).absolute()), "changes": len(plan["diff"])}
            elif args.command == "change-apply":
                result = reviews.apply(store, read_json(args.plan, maximum=32 * 1024 * 1024))
            elif args.command == "add":
                result = store.create(read_json(args.input), args.acknowledge_duplicates)
            elif args.command == "edit":
                result = store.update(args.id, read_json(args.input), args.expected_revision)
            elif args.command == "history":
                result = store.history(args.id, args.limit, args.offset, args.kind, args.before)
            elif args.command == "export":
                write_new(args.output, store.export())
                result = {"path": str(Path(args.output).absolute())}
            elif args.command == "game-export":
                document = gameplay.from_collection(store.export(), args.vehicle_id)
                write_new(args.output, document)
                result = {"path": str(Path(args.output).absolute()), "records": len(document["records"]), "native_verified": False}
            elif args.command == "game-import-preview":
                document = gameplay.to_collection(read_json(args.input, maximum=gameplay.MAX_BYTES))
                plan = transfers.preview(store, document)
                write_new(args.output, plan)
                result = {"path": str(Path(args.output).absolute()), "items": len(plan["items"]), "decisions": plan["decisions"], "native_verified": False}
            elif args.command in ("game-import-apply", "game-import-check"):
                document = gameplay.to_collection(read_json(args.input, maximum=gameplay.MAX_BYTES))
                plan = read_json(args.plan, maximum=32 * 1024 * 1024)
                if not isinstance(plan, dict) or not {"token", "decisions"} <= set(plan): m.fail("Preview the gameplay import first")
                operation = transfers.apply if args.command == "game-import-apply" else transfers.check
                result = operation(store, document, plan["token"], plan["decisions"])
            elif args.command == "import-preview":
                plan = transfers.preview(store, read_json(args.input))
                write_new(args.output, plan)
                result = {"path": str(Path(args.output).absolute()), "items": len(plan["items"]), "decisions": plan["decisions"]}
            elif args.command in ("import-apply", "import-check"):
                plan = read_json(args.plan, maximum=32 * 1024 * 1024)
                if not isinstance(plan, dict) or not {"token", "decisions"} <= set(plan):
                    m.fail("Plan needs token and decisions; run import-preview first")
                operation = transfers.apply if args.command == "import-apply" else transfers.check
                result = operation(store, read_json(args.input), plan["token"], plan["decisions"])
            elif args.command == "backup":
                result = store.backup()
            elif args.command == "adapter-preview":
                result = preview_observations(store, read_json(args.input))
            elif args.command == "adapter-review":
                plan = read_json(args.plan, maximum=32 * 1024 * 1024)
                if not isinstance(plan, dict) or not {"token", "decisions"} <= set(plan): m.fail("Adapter review plan needs token and decisions")
                result = review_observations(store, read_json(args.input), plan["token"], plan["decisions"])
                write_new(args.output, result)
                result = {"path": str(Path(args.output).absolute()), "mutation_available": False}
            elif args.command == "serve":
                if not 0 <= args.port <= 65535:
                    m.fail("Port must be between 0 and 65535 (0 selects a free port)")
                server = create_server(store, args.port)
                print(f"Leonida Garage {__version__} — local offline collection; gameplay controls use the separate Lua mod", flush=True)
                print(f"Data: {store.path}", flush=True)
                print(f"Open: http://127.0.0.1:{server.server_port}/#token={server.token}", flush=True)
                print("Keep this terminal open. Ctrl+C stops the server. Reuse the startup URL to reconnect.", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
                finally:
                    server.server_close()
                return 0
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    except (m.GarageError, OSError, sqlite3.DatabaseError) as exc:
        print(json.dumps({"error": getattr(exc, "code", "storage_error"), "message": str(exc),
                          "details": getattr(exc, "details", None)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
