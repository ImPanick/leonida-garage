import copy
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from leonida_garage import model as m, transfers
from leonida_garage.adapters import preview_observations
from leonida_garage.store import Store


def ref(key="stable-1", slot="slot-1"):
    return {"namespace": "example.synthetic", "profile": "demo", "save_slot": slot, "key": key}


def vehicle(name="Roadster", **extra):
    return {"name": name, "model": "Original synthetic model", "state": "owned", **extra}


def observations():
    return {"contract": "leonida-garage-observations", "version": 1, "source_kind": "synthetic",
            "adapter": {"id": "example.synthetic", "version": "0.1.0", "target_build": "synthetic-v1",
                        "identity_scheme": "synthetic-stable-v1", "capabilities": ["read_vehicles", "stable_vehicle_identity", "profile_identity", "save_slot_identity"], "native_support": False},
            "context": {"mode": "offline", "profile": "demo", "save_slot": "slot-1", "snapshot_id": m.new_id(), "observed_at": m.now()},
            "vehicles": [{"key": "stable-1", "name": "Roadster", "model": "Synthetic observed model", "ownership": "owned", "settings": {"color": "green"}}]}


class ValidationTests(unittest.TestCase):
    def test_strict_json(self):
        for raw in [b'{"name":"a","name":"b"}', b'{"v":NaN}', b'{"v":Infinity}', b'\xff', b'{bad}', b'[' * 2000]:
            with self.subTest(raw=raw[:40]), self.assertRaises(m.GarageError):
                m.strict_json(raw)
        with self.assertRaises(m.GarageError):
            m.strict_json(b" " * (m.MAX_BYTES + 1))

    def test_unicode_and_settings(self):
        value = m.data(vehicle("Cafe\u0301 🚙", notes="Line one\n日本語", customization={"paint": "vert", "__proto__": "literal text"}))
        self.assertEqual(value["name"], "Café 🚙")
        self.assertEqual(value["customization"]["__proto__"], "literal text")
        self.assertEqual(m.strict_json(m.canonical(value)), value)

    def test_invalid_fields_and_types(self):
        cases = [vehicle(""), vehicle(name=123), vehicle(state="verified_owned"), vehicle(native_verified=True),
                 vehicle(favorite=1), vehicle(notes="n" * 20001), vehicle(tags=["Rare", "rare"]), vehicle(tags=["comma,tag"]),
                 vehicle(customization={"one": 1}), vehicle(customization={"e\u0301": "a", "é": "b"}),
                 vehicle(name="nul\0"), vehicle(name="\ud800"), vehicle(loadouts=[{}]),
                 vehicle(active_loadout_id=m.new_id()), vehicle(external_refs=[{**ref(), "namespace": "plate"}])]
        for value in cases:
            with self.subTest(value=str(value)[:60]), self.assertRaises(m.GarageError):
                m.data(value)

    def test_loadout_validation(self):
        preset = {"id": m.new_id(), "name": "Touring", "notes": "", "settings": {"tires": "road"}}
        good = m.data(vehicle(loadouts=[preset], active_loadout_id=preset["id"]))
        self.assertEqual(good["active_loadout_id"], preset["id"])
        with self.assertRaises(m.GarageError):
            m.data(vehicle(loadouts=[preset, {**preset, "id": m.new_id()}]))
        with self.assertRaises(m.GarageError):
            m.integer(True, "revision")


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "original")

    def tearDown(self):
        self.temp.cleanup()

    def test_restart_history_and_manual_claim(self):
        record = self.store.create(vehicle(notes="Sighting · 09:30", favorite=True))
        updated = self.store.update(record["id"], {**record["data"], "state": "observed", "archived": True}, 1)
        reopened = Store(self.root / "original")
        self.assertEqual(reopened.list()["vehicles"], [updated])
        self.assertEqual(reopened.list()["ownership_basis"], "manual catalog claim")
        self.assertEqual([e["action"] for e in reopened.history(record["id"])], ["edit", "create"])
        before = reopened.list()["generation"]
        reopened.update(record["id"], updated["data"], 2)
        self.assertEqual(reopened.list()["generation"], before)

    def test_duplicate_plates_warn_but_are_not_identity(self):
        first = self.store.create(vehicle(plate="SAME"))
        with self.assertRaises(m.GarageError) as error:
            self.store.create(vehicle("Another car", plate="same"))
        self.assertEqual(error.exception.code, "duplicate_candidate")
        second = self.store.create(vehicle("Another car", plate="same"), True)
        self.assertNotEqual(first["id"], second["id"])

    def test_external_identity_uniqueness_and_slots(self):
        self.store.create(vehicle(external_refs=[ref()]))
        with self.assertRaises(m.GarageError) as error:
            self.store.create(vehicle("Second", external_refs=[ref()]))
        self.assertEqual(error.exception.code, "duplicate_identity")
        self.store.create(vehicle("Different slot", external_refs=[ref(slot="slot-2")]))
        self.assertEqual(len(self.store.list()["vehicles"]), 2)

    def test_possible_duplicate_examples_are_bounded(self):
        source = Store(self.root / "source")
        for index in range(12):
            source.create(vehicle(f"Shared plate {index}", plate="SHARED"), True)
        plan = transfers.preview(self.store, source.export())
        self.assertTrue(all(item["status"] == "possible_duplicate" for item in plan["items"]))
        self.assertTrue(all(len(item["possible_duplicates"]) == 5 for item in plan["items"]))
        self.assertTrue(all(item["possible_duplicate_examples_limit"] == 5 for item in plan["items"]))
        self.assertTrue(all(choice == "skip" for choice in plan["decisions"].values()))

    def test_two_simultaneous_writers_preserve_one_revision(self):
        record = self.store.create(vehicle())
        second = Store(self.root / "original")
        barrier = threading.Barrier(2)
        def edit(store, note):
            barrier.wait()
            try:
                return store.update(record["id"], {**record["data"], "notes": note}, 1)["revision"]
            except m.GarageError as error:
                return error.code
        with ThreadPoolExecutor(2) as executor:
            futures = [executor.submit(edit, store, note) for store, note in [(self.store, "one"), (second, "two")]]
            results = [future.result(timeout=10) for future in futures]
        self.assertCountEqual(results, [2, "stale_revision"])
        self.assertEqual(len(self.store.history(record["id"])), 2)

    def test_roundtrip_120_records_and_loadouts(self):
        for index in range(120):
            preset = {"id": m.new_id(), "name": "Touring", "notes": "日本語 🚙", "settings": {"color": "green", "equipment": "manual preference"}}
            self.store.create(vehicle(f"Vehicle {index}", plate=str(index), notes="Manual notes\nsecond line", loadouts=[preset], active_loadout_id=preset["id"]))
        target = Store(self.root / "target")
        export = self.store.export()
        plan = transfers.preview(target, export)
        self.assertTrue(all(item["status"] == "new" for item in plan["items"]))
        self.assertEqual(target.list()["generation"], 0)
        result = transfers.apply(target, export, plan["token"], plan["decisions"])
        self.assertEqual(result["added"], 120)
        self.assertTrue(Path(result["backup_path"]).exists())
        self.assertEqual(target.list()["vehicles"], [{**v, "updated_at": target.list()["vehicles"][i]["updated_at"]} for i, v in enumerate(export["vehicles"])])
        self.assertEqual(Store(self.root / "target").list()["vehicles"], target.list()["vehicles"])
        replay = transfers.apply(target, export, plan["token"], plan["decisions"])
        self.assertTrue(replay["replayed"])
        self.assertEqual(len(target.list()["vehicles"]), 120)
        unchanged = transfers.preview(target, target.export())
        self.assertTrue(all(item["status"] == "unchanged" for item in unchanged["items"]))

    def test_conflict_diff_decision_stale_and_provenance(self):
        original = self.store.create(vehicle(notes="local"))
        incoming = self.store.export()
        incoming["vehicles"][0]["data"]["notes"] = "incoming"
        incoming["vehicles"][0]["revision"] = 90
        plan = transfers.preview(self.store, incoming)
        self.assertEqual(plan["items"][0]["status"], "conflict")
        self.assertEqual(plan["items"][0]["diff"], [{"path": "data.notes", "before": "local", "after": "incoming"}])
        self.assertEqual(plan["decisions"][original["id"]], "keep_local")
        changed_file = copy.deepcopy(incoming)
        changed_file["vehicles"][0]["data"]["notes"] = "unexpected"
        with self.assertRaises(m.GarageError) as error:
            transfers.apply(self.store, changed_file, plan["token"], plan["decisions"])
        self.assertEqual(error.exception.code, "stale_preview")
        plan["decisions"][original["id"]] = "use_incoming"
        result = transfers.apply(self.store, incoming, plan["token"], plan["decisions"])
        self.assertEqual(result["updated"], 1)
        latest = self.store.list()["vehicles"][0]
        self.assertEqual(latest["revision"], 2)
        self.assertEqual(latest["data"]["notes"], "incoming")
        self.assertEqual(self.store.history(original["id"])[0]["context"]["source_revision"], 90)
        restored = self.root / "before-import"
        Store.restore(result["backup_path"], restored)
        self.assertEqual(Store(restored).list()["vehicles"][0]["data"]["notes"], "local")

    def test_local_edit_invalidates_preview(self):
        record = self.store.create(vehicle())
        document = self.store.export()
        plan = transfers.preview(self.store, document)
        self.store.update(record["id"], {**record["data"], "notes": "another writer"}, 1)
        with self.assertRaises(m.GarageError) as error:
            transfers.apply(self.store, document, plan["token"], plan["decisions"])
        self.assertEqual(error.exception.code, "stale_preview")

    def test_import_duplicate_ids_external_clashes_and_soft_duplicates(self):
        self.store.create(vehicle(plate="REPEAT", external_refs=[ref()]))
        source = Store(self.root / "source")
        source.create(vehicle("Similar plate", plate="REPEAT"))
        export = source.export()
        plan = transfers.preview(self.store, export)
        self.assertEqual(plan["items"][0]["status"], "possible_duplicate")
        self.assertEqual(list(plan["decisions"].values()), ["skip"])
        export["vehicles"][0]["data"]["external_refs"] = [ref()]
        blocked = transfers.preview(self.store, export)
        self.assertEqual(blocked["items"][0]["status"], "identity_collision")
        blocked["decisions"][export["vehicles"][0]["id"]] = "add"
        with self.assertRaises(m.GarageError):
            transfers.apply(self.store, export, blocked["token"], blocked["decisions"])
        export["vehicles"].append(copy.deepcopy(export["vehicles"][0]))
        with self.assertRaises(m.GarageError):
            transfers.preview(self.store, export)

    def test_mid_import_failure_rolls_back_and_receipt_not_written(self):
        source = Store(self.root / "source")
        source.create(vehicle("One")); source.create(vehicle("Two"))
        export = source.export(); plan = transfers.preview(self.store, export)
        put, calls = Store.put, []
        def fail_second(*args):
            calls.append(1)
            if len(calls) == 2:
                raise sqlite3.OperationalError("simulated disk full")
            return put(*args)
        with mock.patch.object(Store, "put", side_effect=fail_second), self.assertRaises(m.GarageError):
            transfers.apply(self.store, export, plan["token"], plan["decisions"])
        self.assertEqual(self.store.list()["vehicles"], [])
        self.assertEqual(self.store.list()["generation"], 0)
        with self.store.connection() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM events").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM receipts").fetchone()[0], 0)
        self.assertEqual(transfers.apply(self.store, export, plan["token"], plan["decisions"])["added"], 2)

    def test_backup_failure_prevents_import(self):
        source = Store(self.root / "source"); source.create(vehicle())
        export = source.export(); plan = transfers.preview(self.store, export)
        with mock.patch.object(self.store, "backup", side_effect=OSError("simulated permission failure")), self.assertRaises(OSError):
            transfers.apply(self.store, export, plan["token"], plan["decisions"])
        self.assertEqual(self.store.list()["vehicles"], [])

    def test_backup_restore_preserves_history_and_refuses_overwrite(self):
        record = self.store.create(vehicle(external_refs=[ref()]))
        self.store.update(record["id"], {**record["data"], "notes": "second"}, 1)
        backup = self.store.backup()
        before = Path(backup["path"]).read_bytes()
        recovered = self.root / "recovered"
        Store.restore(backup["path"], recovered)
        self.assertEqual(Store(recovered).history(record["id"]), self.store.history(record["id"]))
        with self.assertRaises(m.GarageError):
            Store.restore(backup["path"], self.root / "original")
        self.assertEqual(Path(backup["path"]).read_bytes(), before)

    def test_import_receipt_survives_exact_backup_recovery(self):
        source = Store(self.root / "source")
        source.create(vehicle())
        document = source.export()
        plan = transfers.preview(self.store, document)
        transfers.apply(self.store, document, plan["token"], plan["decisions"])
        backup = self.store.backup()["path"]
        recovered_dir = self.root / "receipts-recovered"
        Store.restore(backup, recovered_dir)
        recovered = Store(recovered_dir)
        result = transfers.apply(recovered, document, plan["token"], plan["decisions"])
        self.assertTrue(result["replayed"])
        self.assertEqual(len(recovered.list()["vehicles"]), 1)

    def test_corrupt_unsupported_and_altered_backups(self):
        corrupt = self.root / "corrupt.sqlite3"; corrupt.write_bytes(b"not a database")
        with self.assertRaises(m.GarageError):
            Store.restore(corrupt, self.root / "bad-restore")
        self.assertFalse((self.root / "bad-restore").exists())
        backup = self.store.backup()["path"]
        with sqlite3.connect(backup) as conn:
            conn.execute("PRAGMA user_version=999")
        with self.assertRaises(m.GarageError):
            Store.restore(backup, self.root / "unsupported")
        with sqlite3.connect(backup) as conn:
            conn.execute("PRAGMA user_version=1")
            conn.execute("CREATE TABLE extra (value TEXT)")
        with self.assertRaises(m.GarageError):
            Store.restore(backup, self.root / "altered")

    def test_malformed_history_and_hidden_schema_backup_rejected(self):
        record = self.store.create(vehicle())
        backup = self.store.backup()["path"]
        with sqlite3.connect(backup) as conn:
            conn.execute("UPDATE events SET context='invalid json'")
        with self.assertRaises(m.GarageError):
            Store.restore(backup, self.root / "bad-history")
        backup = self.store.backup()["path"]
        with sqlite3.connect(backup) as conn:
            conn.execute("CREATE TABLE sqliteevil (value TEXT)")
        with self.assertRaises(m.GarageError):
            Store.restore(backup, self.root / "hidden-schema")
        self.assertEqual(self.store.list()["vehicles"], [record])

    def test_process_exit_mid_transaction_keeps_last_commit(self):
        record = self.store.create(vehicle(notes="committed"))
        program = """import os, sys
from leonida_garage.store import Store
store = Store(sys.argv[1])
with store.write() as connection:
    before = Store.records(connection)[0]
    after = {**before, 'revision': 2, 'data': {**before['data'], 'notes': 'uncommitted'}}
    Store.put(connection, before, after, 'edit', {'kind': 'manual'})
    Store.bump(connection)
    os._exit(19)
"""
        result = subprocess.run([sys.executable, "-c", program, str(self.root / "original")],
                                cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertEqual(Store(self.root / "original").list()["vehicles"], [record])
        self.assertEqual(len(self.store.history(record["id"])), 1)

    def test_symlink_store_rejected(self):
        alias = self.root / "alias"; alias.symlink_to(self.root / "original", target_is_directory=True)
        with self.assertRaises(m.GarageError):
            Store(alias)

    def test_capacity_failure_preserves_existing_record(self):
        record = self.store.create(vehicle())
        with mock.patch.object(m, "MAX_COLLECTION_BYTES", 10), self.assertRaises(m.GarageError):
            self.store.update(record["id"], {**record["data"], "notes": "large"}, 1)
        self.assertEqual(self.store.list()["vehicles"], [record])

    def test_synthetic_adapter_match_diff_and_slot_isolation(self):
        record = self.store.create(vehicle(external_refs=[ref()]))
        before = self.store.list()
        fixture = observations(); result = preview_observations(self.store, fixture)
        self.assertFalse(result["native_verified"])
        self.assertFalse(result["mutation_available"])
        self.assertEqual(result["rows"][0]["local_vehicle_id"], record["id"])
        self.assertTrue(result["rows"][0]["diff"])
        fixture["context"]["save_slot"] = "slot-2"
        self.assertEqual(preview_observations(self.store, fixture)["rows"][0]["status"], "unmatched")
        self.assertEqual(before, self.store.list())

    def test_adapter_capability_and_identity_gates(self):
        for path, replacement in [("source_kind", "native"), ("mode", "online"), ("mode", "unknown"), ("native_support", True), ("profile", ""), ("save_slot", "")]:
            fixture = observations()
            target = fixture["context"] if path in {"mode", "profile", "save_slot"} else fixture["adapter"] if path == "native_support" else fixture
            target[path] = replacement
            with self.subTest(path=path, replacement=replacement), self.assertRaises(m.GarageError):
                preview_observations(self.store, fixture)
        fixture = observations(); fixture["vehicles"].append(copy.deepcopy(fixture["vehicles"][0]))
        with self.assertRaises(m.GarageError):
            preview_observations(self.store, fixture)
