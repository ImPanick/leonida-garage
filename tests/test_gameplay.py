"""Original synthetic file/CLI evidence. These tests never load a game."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from leonida_garage import gameplay as game, model as m, transfers
from leonida_garage.store import Store

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    profile, vehicle, preset = m.new_id(), m.new_id(), m.new_id()
    return {"format": game.FORMAT, "version": 1, "profile_id": profile, "exported_at": "2026-01-01T12:00:00Z",
            "records": [{"id": vehicle, "origin_profile_id": profile, "revision": 2, "name": "Synthetic roadster", "notes": "Unverified captured definition",
                         "model": "0xF123456789ABCDEF", "state": "observed", "favorite": True, "captured_at": "2026-01-01T11:00:00Z",
                         "updated_at": "2026-01-01T11:30:00Z", "parts": ["0x00000065", "0xFFFFFFFF"],
                         "presets": [{"id": preset, "name": "Original fixture", "notes": "", "captured_at": "2026-01-01T11:30:00Z", "parts": ["0x00000066"]}]}]}


class GameplayBridgeTests(unittest.TestCase):
    def test_exact_definition_roundtrip_preserves_uuids_full64_model_and_origin(self):
        source = fixture()
        collection = game.to_collection(source)
        row = collection["vehicles"][0]
        self.assertEqual(row["id"], source["records"][0]["id"])
        self.assertEqual(row["data"]["external_refs"][0]["save_slot"], game.SCOPE)
        self.assertEqual(game.from_collection(collection), source)

    def test_512_uint32_parts_chunk_without_precision_loss_or_text_overflow(self):
        source = fixture(); source["records"][0]["parts"] = [f"0x{i:08X}" for i in range(1, 513)]
        collection = game.to_collection(source)
        settings = collection["vehicles"][0]["data"]["customization"]
        self.assertLessEqual(max(map(len, settings.values())), 1000)
        self.assertEqual(game.from_collection(collection), source)
        source["records"][0]["parts"].append("0xFFFFFFFF")
        with self.assertRaises(m.GarageError): game.to_collection(source)

    def test_unknown_versions_fields_native_handles_and_malformed_claims_rejected(self):
        cases = []
        for key, value in (("entity", 1), ("notes", "two\nlines"), ("model", "0x1234"), ("model", "0x0000000000000000"),
                           ("favorite", 1), ("revision", True), ("parts", ["0xFFFFFFFFFFFFFFFF"]), ("parts", ["0x00000000"]),
                           ("parts", ["0x00000002", "0x00000001"]), ("parts", ["0x00000001", "0x00000001"]),
                           ("captured_at", "2026-02-31T11:00:00Z"), ("name", "x" * 41)):
            raw = fixture(); raw["records"][0][key] = value; cases.append(raw)
        raw = fixture(); raw["version"] = 2; cases.append(raw)
        raw = fixture(); raw["records"].append(copy.deepcopy(raw["records"][0])); cases.append(raw)
        raw = fixture(); raw["records"][0]["presets"] *= 13; cases.append(raw)
        for raw in cases:
            with self.subTest(raw=raw.keys()), self.assertRaises(m.GarageError): game.to_collection(raw)

    def test_desktop_export_refuses_incomplete_arbitrary_or_ambiguous_settings(self):
        base = game.to_collection(fixture())
        for key, value in (("vicehook.parts_full", "false"), ("vicehook.parts_count", "1"), ("vicehook.parts.02", "0x00000001"), ("vicehook.sdk_version", "0.17.0")):
            source = copy.deepcopy(base); source["vehicles"][0]["data"]["customization"][key] = value
            with self.assertRaises(m.GarageError): game.from_collection(source)
        source = copy.deepcopy(base); source["vehicles"][0]["data"]["external_refs"] = []
        with self.assertRaises(m.GarageError): game.from_collection(source)
        source = copy.deepcopy(base); source["vehicles"][0]["data"]["loadouts"][0]["settings"]["vicehook.model_key"] = "0x0000000000000001"
        with self.assertRaises(m.GarageError): game.from_collection(source)

    def test_unrelated_collection_records_are_skipped_or_explicit_selection_rejected(self):
        source = game.to_collection(fixture()); other = copy.deepcopy(source["vehicles"][0])
        other["id"] = m.new_id(); other["data"] = m.data({"name": "Manual text preferences"}); source["vehicles"].append(other)
        self.assertEqual(len(game.from_collection(source)["records"]), 1)
        with self.assertRaises(m.GarageError): game.from_collection(source, [other["id"]])
        with self.assertRaises(m.GarageError): game.from_collection(source, [m.new_id()])

    def test_gameplay_import_preserves_existing_personal_data_by_default_and_previews_conflicts(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder); source = fixture(); document = game.to_collection(source)
            plan = transfers.preview(store, document); transfers.apply(store, document, plan["token"], plan["decisions"])
            row = store.list()["vehicles"][0]
            data = {**row["data"], "tags": ["personal"], "notes": "My local note"}
            store.update(row["id"], data, row["revision"])
            source["records"][0]["notes"] = "Incoming claim"
            plan = transfers.preview(store, game.to_collection(source))
            self.assertEqual(plan["items"][0]["status"], "conflict")
            self.assertEqual(plan["decisions"][row["id"]], "keep_local")
            self.assertTrue(any(change["path"] == "data.tags" for change in plan["items"][0]["diff"]))
            transfers.apply(store, game.to_collection(source), plan["token"], plan["decisions"])
            self.assertEqual(store.list()["vehicles"][0]["data"]["tags"], ["personal"])

    def test_real_cli_review_apply_replay_conflict_export_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); source = fixture(); incoming = root / "in.json"; incoming.write_text(json.dumps(source))
            plan_path = root / "plan.json"
            def cli(*args, expected=0):
                result = subprocess.run([sys.executable, "-m", "leonida_garage", "--data-dir", str(root / "data"), *map(str, args)],
                                        cwd=ROOT, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, expected, result.stderr)
                return json.loads(result.stdout if expected == 0 else result.stderr)
            cli("game-import-preview", "--input", incoming, "--output", plan_path)
            self.assertTrue(cli("game-import-check", "--input", incoming, "--plan", plan_path)["can_apply"])
            self.assertEqual(cli("game-import-apply", "--input", incoming, "--plan", plan_path)["added"], 1)
            self.assertTrue(cli("game-import-apply", "--input", incoming, "--plan", plan_path)["replayed"])
            output = root / "out.json"; result = cli("game-export", "--output", output)
            self.assertFalse(result["native_verified"])
            exported = game.exchange(json.loads(output.read_text()))
            self.assertEqual(exported["records"][0]["id"], source["records"][0]["id"])
            original = output.read_bytes(); cli("game-export", "--output", output, expected=2); self.assertEqual(output.read_bytes(), original)
            source["records"][0]["notes"] = "Incoming change"; incoming.write_text(json.dumps(source)); conflict = root / "conflict.json"
            cli("game-import-preview", "--input", incoming, "--output", conflict)
            plan = json.loads(conflict.read_text()); self.assertEqual(plan["items"][0]["status"], "conflict")
            source["records"][0]["notes"] = "Changed again"; incoming.write_text(json.dumps(source))
            self.assertEqual(cli("game-import-apply", "--input", incoming, "--plan", conflict, expected=2)["error"], "stale_preview")
            incoming.write_text('{"format":"a","format":"b"}')
            cli("game-import-preview", "--input", incoming, "--output", root / "bad.json", expected=2)

    @unittest.skipUnless(os.environ.get("GARAGE_LUA"), "Set GARAGE_LUA to Lua 5.4.7 for cross-language entrypoint verification")
    def test_real_lua_export_through_python_cli_and_back_into_lua_schema(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); incoming = root / "lua-out.json"
            subprocess.run([os.environ["GARAGE_LUA"], "tests/lua/test_gameplay.lua", "--emit", str(incoming)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            def cli(*args):
                subprocess.run([sys.executable, "-m", "leonida_garage", "--data-dir", str(root / "data"), *map(str, args)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            plan = root / "plan.json"; output = root / "python-out.json"
            cli("game-import-preview", "--input", incoming, "--output", plan)
            cli("game-import-apply", "--input", incoming, "--plan", plan)
            cli("game-export", "--output", output)
            subprocess.run([os.environ["GARAGE_LUA"], "tests/lua/test_gameplay.lua", "--validate", str(output)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__": unittest.main()
