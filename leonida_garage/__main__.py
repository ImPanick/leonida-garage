"""Run with python3 -m leonida_garage; no runtime dependencies."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from . import __version__, model as m, transfers
from .adapters import preview_observations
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
    export = sub.add_parser("export")
    export.add_argument("--output", required=True)
    preview = sub.add_parser("import-preview")
    preview.add_argument("--input", required=True)
    preview.add_argument("--output", required=True, help="Reviewable plan with editable decisions")
    apply = sub.add_parser("import-apply")
    apply.add_argument("--input", required=True)
    apply.add_argument("--plan", required=True)
    sub.add_parser("backup")
    restore = sub.add_parser("restore")
    restore.add_argument("--input", required=True, help="Trusted app-created SQLite backup")
    restore.add_argument("--into", required=True, help="New or empty data directory")
    adapter = sub.add_parser("adapter-preview")
    adapter.add_argument("--input", required=True)
    return result


def main(argv=None):
    if os.name == "posix":
        os.umask(0o077)
    args = parser().parse_args(argv)
    try:
        if args.command == "restore":
            result = Store.restore(args.input, args.into)
        else:
            store = Store(args.data_dir)
            if args.command in {"init", "status"}:
                result = store.status()
            elif args.command == "list":
                result = store.list()
            elif args.command == "add":
                result = store.create(read_json(args.input), args.acknowledge_duplicates)
            elif args.command == "edit":
                result = store.update(args.id, read_json(args.input), args.expected_revision)
            elif args.command == "history":
                result = store.history(args.id)
            elif args.command == "export":
                write_new(args.output, store.export())
                result = {"path": str(Path(args.output).absolute())}
            elif args.command == "import-preview":
                plan = transfers.preview(store, read_json(args.input))
                write_new(args.output, plan)
                result = {"path": str(Path(args.output).absolute()), "items": len(plan["items"]), "decisions": plan["decisions"]}
            elif args.command == "import-apply":
                plan = read_json(args.plan, maximum=16 * 1024 * 1024)
                if not isinstance(plan, dict) or not {"token", "decisions"} <= set(plan):
                    m.fail("Plan needs token and decisions; run import-preview first")
                result = transfers.apply(store, read_json(args.input), plan["token"], plan["decisions"])
            elif args.command == "backup":
                result = store.backup()
            elif args.command == "adapter-preview":
                result = preview_observations(store, read_json(args.input))
            elif args.command == "serve":
                if not 0 <= args.port <= 65535:
                    m.fail("Port must be between 0 and 65535 (0 selects a free port)")
                server = create_server(store, args.port)
                print(f"Leonida Garage {__version__} — local offline collection; native support: unavailable", flush=True)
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
