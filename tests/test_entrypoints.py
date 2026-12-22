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
        next(v for v in incoming["vehicles"] if v["id"] == record["id"])["data"]["notes"] = "Imported HTTP note"
        status, plan, _ = self.call("/api/import-preview", incoming); self.assertEqual(status, 200)
        self.assertEqual(next(i for i in plan["items"] if i["id"] == record["id"])["status"], "conflict")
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

    def test_http_resources_queries_compare_review_undo_and_reconciliation(self):
        from leonida_garage.model import new_id
        from test_core import observations
        garage = self.call("/api/resources", {"kind": "garage", "data": {"name": "HTTP Garage " + new_id()[:8], "capacity": 2}})[1]
        variant_id, preset_id = new_id(), new_id()
        model = self.call("/api/resources", {"kind": "catalog", "data": {"name": "HTTP Model " + new_id()[:8], "manufacturer": "Original fixture", "variants": [{"id": variant_id, "name": "Touring", "description": "Original", "archived": False}]}})[1]
        payload = {"name": "HTTP collector car", "state": "owned", "favorite": True, "tags": ["rare"], "notes": "before review", "customization": {"paint": "green"},
                   "loadouts": [{"id": preset_id, "name": "Weekend", "notes": "", "settings": {"paint": "red"}}], "catalog_id": model["id"], "variant_id": variant_id,
                   "garage_id": garage["id"], "garage_slot": 2, "external_refs": [{"namespace": "example.synthetic", "profile": "demo", "save_slot": "slot-1", "key": "stable-1"}]}
        status, record, _ = self.call("/api/vehicles", {"data": payload}); self.assertEqual(status, 201)
        self.assertEqual(self.call("/api/resources", {"kind": [], "data": {"name": "bad"}})[0], 400)
        self.assertEqual(self.call("/api/resources", {"kind": "garage", "id": garage["id"], "expected_revision": 1, "data": {**garage["data"], "capacity": 1}})[0], 409)
        result = self.call("/api/query?garage=" + garage["id"] + "&tag=RARE&favorite=true")[1]
        self.assertEqual([r["id"] for r in result["vehicles"]], [record["id"]])
        self.assertEqual(next(g for g in self.call("/api/dashboard")[1]["garages"] if g["id"] == garage["id"])["reserved"], 1)
        self.assertEqual(self.call("/api/query?q=one&q=two")[0], 400)
        self.assertEqual(self.call("/api/query?" + "&".join(f"field{i}=x" for i in range(21)))[0], 400)
        self.assertEqual(self.call("/api/history/" + record["id"] + "?limit=0")[0], 400)
        result = self.call("/api/compare", {"left": {"vehicle_id": record["id"], "loadout_id": None}, "right": {"vehicle_id": record["id"], "loadout_id": preset_id}})[1]
        self.assertEqual(result["diff"][0]["path"], "settings.paint")
        plan = self.call("/api/change-preview", {"id": record["id"], "data": {**record["data"], "notes": "reviewed"}, "expected_revision": 1})[1]
        status, saved, _ = self.call("/api/change-apply", plan); self.assertEqual(status, 200); self.assertEqual(saved["vehicle"]["revision"], 2)
        history = self.call("/api/history/" + record["id"])[1]
        undo = self.call("/api/undo-preview", {"id": record["id"], "source_sequence": history[-1]["sequence"]})[1]
        undone = self.call("/api/change-apply", undo)[1]
        self.assertEqual(undone["vehicle"]["data"]["notes"], "before review")
        self.assertTrue(self.call("/api/change-apply", undo)[1]["replayed"])
        fixture = observations(); plan = self.call("/api/adapter-preview", fixture)[1]
        before = self.call("/api/vehicles")[1]
        report = self.call("/api/adapter-review", {"snapshot": fixture, "token": plan["token"], "decisions": plan["decisions"]})[1]
        self.assertFalse(report["mutation_available"]); self.assertEqual(before, self.call("/api/vehicles")[1])
        self.assertEqual(len(self.call("/api/history/" + model["id"] + "?kind=catalog")[1]), 1)


class CollectorCliTests(unittest.TestCase):
    def test_real_cli_resources_compare_review_undo_and_doctor(self):
        from leonida_garage.model import new_id
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); data = root / "data"
            def file(name, value):
                path = root / name; path.write_text(json.dumps(value)); return path
            def cli(*args):
                result = subprocess.run([sys.executable, "-m", "leonida_garage", "--data-dir", str(data), *map(str,args)], cwd=ROOT, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr); return json.loads(result.stdout)
            garage = cli("resource-add", "garage", "--input", file("garage.json", {"name": "CLI garage", "capacity": 2}))
            model = cli("resource-add", "catalog", "--input", file("catalog.json", {"name": "CLI model", "manufacturer": "Original"}))
            vehicle = cli("add", "--input", file("vehicle.json", {"name": "CLI collector", "state": "owned", "garage_id": garage["id"], "garage_slot": 1, "catalog_id": model["id"]}))
            self.assertEqual(cli("dashboard")["garages"][0]["reserved"], 1)
            self.assertEqual(cli("query", "--input", file("query.json", {"garage": garage["id"]}))["total"], 1)
            comparison = {"left": {"vehicle_id": vehicle["id"], "loadout_id": None}, "right": {"vehicle_id": vehicle["id"], "loadout_id": None}}
            self.assertEqual(cli("compare", "--input", file("compare.json", comparison))["diff"], [])
            plan = root / "change.json"
            cli("change-preview", vehicle["id"], "--input", file("change-data.json", {**vehicle["data"], "notes": "reviewed"}), "--expected-revision", 1, "--output", plan)
            self.assertEqual(cli("change-apply", "--plan", plan)["vehicle"]["revision"], 2)
            sequence = cli("history", vehicle["id"])[-1]["sequence"]; undo = root / "undo.json"
            cli("undo-preview", vehicle["id"], "--sequence", sequence, "--output", undo)
            self.assertEqual(cli("change-apply", "--plan", undo)["vehicle"]["data"]["notes"], "")
            self.assertEqual(cli("doctor", "--input", data / "garage.sqlite3")["resources"], 2)
