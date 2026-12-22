import copy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib import error, request

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def test_real_cli_add_edit_export_import_backup_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); data = root / "data"
            def cli(*args, data_dir=data, expected=0):
                result = subprocess.run([sys.executable, "-m", "leonida_garage", "--data-dir", str(data_dir), *map(str, args)],
                                        cwd=ROOT, text=True, capture_output=True, timeout=15)
                self.assertEqual(result.returncode, expected, result.stderr)
                return json.loads(result.stdout if not expected else result.stderr)
            self.assertEqual(cli("init")["integrity"], ["ok"])
            input_path = root / "vehicle.json"; input_path.write_text(json.dumps({"name": "Original CLI Roadster", "state": "desired", "notes": "Unicode 🚙"}), encoding="utf-8")
            vehicle = cli("add", "--input", input_path)
            vehicle["data"]["notes"] = "Edited through CLI"
            input_path.write_text(json.dumps(vehicle["data"]), encoding="utf-8")
            cli("edit", vehicle["id"], "--input", input_path, "--expected-revision", 1)
            self.assertEqual(cli("edit", vehicle["id"], "--input", input_path, "--expected-revision", 1, expected=2)["error"], "stale_revision")
            export_path = root / "export.json"; cli("export", "--output", export_path)
            cli("export", "--output", export_path, expected=2)  # Existing exports are never overwritten.
            plan_path = root / "plan.json"; target = root / "imported"
            cli("import-preview", "--input", export_path, "--output", plan_path, data_dir=target)
            self.assertEqual(cli("import-apply", "--input", export_path, "--plan", plan_path, data_dir=target)["added"], 1)
            self.assertTrue(cli("import-apply", "--input", export_path, "--plan", plan_path, data_dir=target)["replayed"])
            backup = cli("backup")
            recovered = root / "recovered"; cli("restore", "--input", backup["path"], "--into", recovered)
            self.assertEqual(cli("list", data_dir=recovered)["vehicles"], cli("list")["vehicles"])
            self.assertEqual(len(cli("history", vehicle["id"], data_dir=recovered)), 2)


class HttpEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.process = subprocess.Popen([sys.executable, "-m", "leonida_garage", "--data-dir", cls.temp.name, "serve", "--port", "0"],
                                       cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        lines = [cls.process.stdout.readline() for _ in range(4)]
        match = re.search(r"Open: (http://127\.0\.0\.1:\d+)/#token=(\S+)", "".join(lines))
        if not match:
            cls.process.terminate()
            raise RuntimeError("Server did not print a loopback startup URL")
        cls.base, cls.token = match.groups()

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.communicate(timeout=10)
        cls.temp.cleanup()

    def call(self, path, body=None, *, auth=True, headers=None, raw=None):
        hdr = {"Authorization": "Bearer " + self.token} if auth else {}
        if headers: hdr.update(headers)
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None: hdr.setdefault("Content-Type", "application/json")
        req = request.Request(self.base + path, data=data, headers=hdr)
        try:
            response = request.urlopen(req, timeout=15)
        except error.HTTPError as exc:
            response = exc
        with response:
            raw_response = response.read()
            value = json.loads(raw_response) if "application/json" in response.headers.get("Content-Type", "") else raw_response
            return response.status, value, response.headers

    def test_static_and_access_boundaries(self):
        for path in ["/", "/app.js", "/style.css"]:
            status, body, headers = self.call(path, auth=False)
            self.assertEqual(status, 200)
            self.assertGreater(len(body), 100)
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.call("/api/vehicles", auth=False)[0], 401)
        self.assertEqual(self.call("/api/vehicles", headers={"Origin": "https://example.invalid"})[0], 403)
        self.assertEqual(self.call("/api/vehicles", headers={"Host": "attacker.invalid"})[0], 403)
        self.assertEqual(self.call("/api/vehicles", headers={"Authorization": "Bearer é"})[0], 401)
        self.assertEqual(self.call("/../.development/vision.md")[0], 404)
        self.assertEqual(self.call("/api/vehicles", raw=b'{"data":{"name":"one","name":"two"}}')[0], 400)
        self.assertEqual(self.call("/api/backup", {}, headers={"Content-Type": "text/plain"})[0], 415)

    def test_http_full_vehicle_loadout_import_history_recovery_workflow(self):
        from leonida_garage.model import new_id
        preset = {"id": new_id(), "name": "Weekend", "notes": "Original test", "settings": {"paint": "green"}}
        status, record, _ = self.call("/api/vehicles", {"data": {"name": "HTTP example", "state": "owned", "notes": "Manual claim", "loadouts": [preset], "active_loadout_id": preset["id"]}})
        self.assertEqual(status, 201)
        data = {**record["data"], "notes": "Updated HTTP note"}
        self.assertEqual(self.call("/api/vehicles/" + record["id"], {"data": data, "expected_revision": 1})[0], 200)
        self.assertEqual(self.call("/api/vehicles/" + record["id"], {"data": data, "expected_revision": 1})[0], 409)
        status, export, _ = self.call("/api/export"); self.assertEqual(status, 200)
        incoming = copy.deepcopy(export)
        incoming["vehicles"][0]["data"]["notes"] = "Imported HTTP note"
        status, plan, _ = self.call("/api/import-preview", incoming); self.assertEqual(status, 200)
        self.assertEqual(plan["items"][0]["status"], "conflict")
        plan["decisions"][record["id"]] = "use_incoming"
        payload = {"document": incoming, "token": plan["token"], "decisions": plan["decisions"]}
        status, receipt, _ = self.call("/api/import-apply", payload); self.assertEqual(status, 200)
        self.assertTrue(Path(receipt["backup_path"]).is_file())
        self.assertTrue(self.call("/api/import-apply", payload)[1]["replayed"])
        status, history, _ = self.call("/api/history/" + record["id"]); self.assertEqual(status, 200)
        self.assertEqual([event["action"] for event in history], ["import", "edit", "create"])
        self.assertEqual(history[0]["after"]["data"]["loadouts"], [preset])
        self.assertEqual(self.call("/api/backup", {})[0], 201)
        self.assertFalse(self.call("/api/status")[1]["native_support"])
