"""Loopback-only, token-authenticated HTTP entry point with original static UI."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import sqlite3
from urllib.parse import parse_qs, urlsplit

from . import model as m
from . import transfers, reviews, collector
from .adapters import preview_observations, review_observations

STATIC = Path(__file__).with_name("static")


class Handler(BaseHTTPRequestHandler):
    server_version = "LeonidaGarage/0.2"
    sys_version = ""

    def log_message(self, *_):
        pass  # Never log tokens, local notes or uploaded content.

    def response(self, value, status=200, *, content_type="application/json; charset=utf-8", attachment=None):
        raw = value if isinstance(value, bytes) else m.canonical(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(raw)

    def validate_access(self, api):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host:
            raise m.GarageError("Invalid Host; use the printed loopback URL", "forbidden_host", 403)
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + host:
            raise m.GarageError("Cross-origin requests are forbidden", "forbidden_origin", 403)
        if api:
            supplied = self.headers.get("Authorization", "")
            if not secrets.compare_digest(supplied.encode("utf-8"), ("Bearer " + self.server.token).encode("utf-8")):
                raise m.GarageError("Session token required; use the startup URL", "unauthorized", 401)

    def body(self):
        if self.headers.get_content_type() != "application/json":
            raise m.GarageError("Send application/json", "content_type", 415)
        if self.headers.get("Transfer-Encoding"):
            m.fail("Chunked requests are unsupported")
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            m.fail("Invalid request length")
        if not 0 <= length <= m.MAX_BYTES:
            raise m.GarageError("Request length must be 0–4 MiB", "too_large", 413)
        raw = self.rfile.read(length)
        if len(raw) != length:
            m.fail("Incomplete request")
        return m.strict_json(raw)

    def dispatch(self, method):
        path = urlsplit(self.path).path
        query_values = parse_qs(urlsplit(self.path).query, keep_blank_values=True, max_num_fields=20)
        if any(len(values) != 1 for values in query_values.values()): m.fail("Repeated query parameters are unsupported")
        options = {key: values[0] for key, values in query_values.items()}
        api = path.startswith("/api/")
        self.validate_access(api)
        if method == "GET" and not api:
            assets = {"/": ("index.html", "text/html; charset=utf-8"),
                      "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                      "/collector.js": ("collector.js", "text/javascript; charset=utf-8"),
                      "/style.css": ("style.css", "text/css; charset=utf-8")}
            if path not in assets:
                raise m.GarageError("Not found", "not_found", 404)
            name, mime = assets[path]
            return self.response((STATIC / name).read_bytes(), content_type=mime)
        store = self.server.store
        if method == "GET":
            if path == "/api/status":
                return self.response(store.status())
            if path == "/api/vehicles":
                return self.response(store.list())
            if path == "/api/dashboard":
                return self.response(collector.dashboard(store.list()))
            if path == "/api/query":
                return self.response(collector.query(store.list(), options))
            if path == "/api/export":
                return self.response(store.export(), attachment="leonida-garage.json")
            if path.startswith("/api/history/"):
                m.object_keys(options, {"limit", "offset", "kind", "before"})
                try:
                    limit, offset = int(options.get("limit", "100")), int(options.get("offset", "0"))
                    cursor = int(options["before"]) if "before" in options else None
                except ValueError: m.fail("Invalid history pagination")
                return self.response(store.history(path.removeprefix("/api/history/"), limit, offset, options.get("kind", "vehicle"), cursor))
        if method == "POST":
            body = self.body()
            if path == "/api/resources":
                m.object_keys(body, {"kind", "data", "id", "expected_revision"}, {"kind", "data"})
                if "id" in body:
                    if "expected_revision" not in body: m.fail("expected_revision is required")
                    return self.response(store.update_resource(body["kind"], body["id"], body["data"], body["expected_revision"]))
                return self.response(store.create_resource(body["kind"], body["data"]), 201)
            if path == "/api/compare":
                m.object_keys(body, {"left", "right"}, {"left", "right"})
                return self.response(collector.compare(store.list(), body["left"], body["right"]))
            if path == "/api/change-preview":
                m.object_keys(body, {"id", "data", "expected_revision"}, {"id", "data", "expected_revision"})
                return self.response(reviews.preview(store, body["id"], body["data"], body["expected_revision"]))
            if path == "/api/undo-preview":
                m.object_keys(body, {"id", "source_sequence"}, {"id", "source_sequence"})
                return self.response(reviews.preview(store, body["id"], action="undo", source_sequence=body["source_sequence"]))
            if path == "/api/change-apply":
                return self.response(reviews.apply(store, body))
            if path == "/api/vehicles":
                m.object_keys(body, {"data", "acknowledge_duplicates"}, {"data"})
                return self.response(store.create(body["data"], body.get("acknowledge_duplicates", False)), 201)
            if path.startswith("/api/vehicles/"):
                m.object_keys(body, {"data", "expected_revision"}, {"data", "expected_revision"})
                return self.response(store.update(path.removeprefix("/api/vehicles/"), body["data"], body["expected_revision"]))
            if path == "/api/import-preview":
                return self.response(transfers.preview(store, body))
            if path in ("/api/import-apply", "/api/import-check"):
                m.object_keys(body, {"document", "token", "decisions"}, {"document", "token", "decisions"})
                operation = transfers.apply if path == "/api/import-apply" else transfers.check
                return self.response(operation(store, body["document"], body["token"], body["decisions"]))
            if path == "/api/adapter-preview":
                return self.response(preview_observations(store, body))
            if path == "/api/adapter-review":
                m.object_keys(body, {"snapshot", "token", "decisions"}, {"snapshot", "token", "decisions"})
                return self.response(review_observations(store, body["snapshot"], body["token"], body["decisions"]))
            if path == "/api/backup":
                m.object_keys(body, set())
                return self.response(store.backup(), 201)
        raise m.GarageError("Not found", "not_found", 404)

    def handle_method(self, method):
        self.connection.settimeout(10)
        try:
            self.dispatch(method)
        except m.GarageError as exc:
            self.response({"error": exc.code, "message": str(exc), "details": exc.details}, exc.status)
        except ValueError:
            self.response({"error": "invalid_input", "message": "Invalid request/query encoding or field count"}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (sqlite3.DatabaseError, OSError):
            self.response({"error": "storage_error", "message": "Storage unavailable; check disk space, permissions and database integrity. Original data was not reset."}, 503)

    def do_GET(self):
        self.handle_method("GET")

    def do_POST(self):
        self.handle_method("POST")

    def do_OPTIONS(self):
        self.response({"error": "method_not_allowed"}, 405)


def create_server(store, port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.store = store
    server.token = secrets.token_urlsafe(32)
    return server
