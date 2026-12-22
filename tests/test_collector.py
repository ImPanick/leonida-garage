import copy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from leonida_garage import collector, migration, model as m, reviews, transfers
from leonida_garage.adapters import preview_observations, review_observations
from leonida_garage.schema import APPLICATION_ID, LEGACY_SCHEMA, validate_content
from leonida_garage.store import Store
from test_core import observations, vehicle


def legacy_database(directory, count=1):
    directory.mkdir()
    path = directory / "garage.sqlite3"
    collection_id = m.new_id()
    records = []
    with sqlite3.connect(path) as conn:
        for sql in LEGACY_SCHEMA.values(): conn.execute(sql)
        conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
        conn.execute("PRAGMA user_version=1")
        conn.executemany("INSERT INTO meta VALUES (?,?)", [("collection_id", collection_id), ("generation", str(count*2))])
        for index in range(count):
            identifier, at = m.new_id(), m.now()
            data = {key: value for key, value in m.data(vehicle(f"Legacy {index}", notes="original 日本語")).items() if key in m.LEGACY_DATA_KEYS}
            first = {"id": identifier, "revision": 1, "created_at": at, "updated_at": at,
                     "origin": {"kind": "manual", "collection_id": collection_id, "vehicle_id": identifier}, "data": data}
            Store.put(conn, None, first, "create", {"kind": "manual"})
            final = {**first, "revision": 2, "updated_at": m.now(), "data": {**data, "notes": "latest legacy note"}}
            Store.put(conn, first, final, "edit", {"kind": "manual"})
            records.append(final)
    return path, records


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "data")

    def tearDown(self): self.temp.cleanup()

    def garage(self, name="Home", capacity=2):
        return self.store.create_resource("garage", {"name": name, "capacity": capacity})

    def catalog(self, name="Original model", variant_id=None):
        return self.store.create_resource("catalog", {"name": name, "manufacturer": "Original maker",
            "variants": [{"id": variant_id or m.new_id(), "name": "Touring", "description": "User authored", "archived": False}]})

    def test_capacity_allocations_archive_and_shrink(self):
        garage = self.garage()
        first = self.store.create(vehicle(garage_id=garage["id"], garage_slot=2))
        with self.assertRaises(m.GarageError): self.store.create(vehicle("Conflict", garage_id=garage["id"], garage_slot=2))
        with self.assertRaises(m.GarageError): self.store.update_resource("garage", garage["id"], {**garage["data"], "capacity": 1}, 1)
        archived = self.store.update(first["id"], {**first["data"], "archived": True}, 1)
        stats = collector.dashboard(self.store.list())
        self.assertEqual(stats["garages"][0]["reserved"], 1)
        self.assertEqual(stats["garages"][0]["next_free_slot"], 1)
        with self.assertRaises(m.GarageError): self.store.update(first["id"], {**archived["data"], "state": "desired"}, 2)
        self.store.update(first["id"], {**archived["data"], "garage_id": None, "garage_slot": None, "state": "desired"}, 2)
        self.assertEqual(collector.dashboard(self.store.list())["garages"][0]["reserved"], 0)

    def test_archived_garage_keeps_existing_but_rejects_new_links(self):
        garage = self.garage()
        first = self.store.create(vehicle(garage_id=garage["id"], garage_slot=1))
        self.store.update_resource("garage", garage["id"], {**garage["data"], "archived": True}, 1)
        self.store.update(first["id"], {**first["data"], "notes": "Existing reservation"}, 1)
        with self.assertRaises(m.GarageError): self.store.create(vehicle("New", garage_id=garage["id"], garage_slot=2))

    def test_two_concurrent_allocations_cannot_share_slot(self):
        garage = self.garage(capacity=1)
        records = [self.store.create(vehicle(name)) for name in ("One", "Two")]
        barrier = threading.Barrier(2)
        def allocate(record):
            barrier.wait()
            try:
                self.store.update(record["id"], {**record["data"], "garage_id": garage["id"], "garage_slot": 1}, 1)
                return "saved"
            except m.GarageError as error: return error.code
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(allocate, records))
        self.assertCountEqual(results, ["saved", "allocation_conflict"])
        self.assertEqual(collector.dashboard(self.store.list())["garages"][0]["reserved"], 1)

    def test_catalog_variant_identity_rename_and_reference_protection(self):
        model = self.catalog()
        variant = model["data"]["variants"][0]["id"]
        car = self.store.create(vehicle(catalog_id=model["id"], variant_id=variant))
        renamed = self.store.update_resource("catalog", model["id"], {**model["data"], "name": "Renamed", "variants": [{**model["data"]["variants"][0], "name": "Grand Touring"}]}, 1)
        self.assertEqual(self.store.list()["vehicles"][0]["data"]["variant_id"], variant)
        self.assertEqual(self.store.list()["vehicles"][0]["data"]["model"], car["data"]["model"])
        with self.assertRaises(m.GarageError): self.store.update_resource("catalog", model["id"], {**renamed["data"], "variants": []}, 2)
        other = self.catalog("Another")
        with self.assertRaises(m.GarageError): self.store.update(car["id"], {**car["data"], "catalog_id": other["id"]}, 1)
        archived = self.store.update_resource("catalog", model["id"], {**renamed["data"], "variants": [{**renamed["data"]["variants"][0], "archived": True}]}, 2)
        self.store.update(car["id"], {**car["data"], "notes": "Still linked"}, 1)
        with self.assertRaises(m.GarageError): self.store.create(vehicle("New link", catalog_id=model["id"], variant_id=variant))
        self.assertEqual(len(self.store.history(archived["id"], kind="catalog")), 3)

    def test_resource_duplicate_names_stale_revision_and_invalid_inputs(self):
        garage = self.garage()
        with self.assertRaises(m.GarageError): self.garage("HOME")
        self.store.update_resource("garage", garage["id"], {**garage["data"], "notes": "updated"}, 1)
        with self.assertRaises(m.GarageError): self.store.update_resource("garage", garage["id"], garage["data"], 1)
        for kind, value in [([], {"name": "bad"}), ("garage", {"name": "bad", "capacity": True}), ("garage", {"name": "bad", "capacity": 0}), ("catalog", {"name": "bad", "variants": [{}]})]:
            with self.subTest(kind=kind), self.assertRaises(m.GarageError): self.store.create_resource(kind, value)

    def test_complete_collection_export_import_backup_and_resource_history(self):
        garage, model = self.garage(), self.catalog()
        self.store.create(vehicle(catalog_id=model["id"], variant_id=model["data"]["variants"][0]["id"], garage_id=garage["id"], garage_slot=1))
        self.store.update_resource("garage", garage["id"], {**garage["data"], "notes": "dated update"}, 1)
        target = Store(self.root / "target")
        document = self.store.export(); plan = transfers.preview(target, document)
        self.assertEqual(plan["validation_errors"], [])
        self.assertTrue(transfers.check(target, document, plan["token"], plan["decisions"])["can_apply"])
        result = transfers.apply(target, document, plan["token"], plan["decisions"])
        self.assertEqual((result["resources_added"], result["added"]), (2, 1))
        self.assertEqual(target.list()["vehicles"][0]["data"]["garage_id"], garage["id"])
        backup = self.store.backup()["path"]; recovered = self.root / "recovered"
        Store.restore(backup, recovered)
        self.assertEqual(Store(recovered).list(), self.store.list())
        self.assertEqual(Store(recovered).history(garage["id"], kind="garage"), self.store.history(garage["id"], kind="garage"))

    def test_skipped_resource_dependency_rejects_before_backup_or_write(self):
        garage = self.garage(); self.store.create(vehicle(garage_id=garage["id"], garage_slot=1))
        target = Store(self.root / "target")
        document = self.store.export(); plan = transfers.preview(target, document)
        plan["decisions"]["garage/" + garage["id"]] = "skip"
        with self.assertRaises(m.GarageError): transfers.apply(target, document, plan["token"], plan["decisions"])
        self.assertEqual(target.list()["vehicles"], [])
        self.assertEqual(target.list()["garages"], [])
        self.assertFalse((target.directory / "backups").exists())

    def test_resource_conflict_choices_resolve_allocation_dependencies(self):
        garage = self.garage(capacity=1)
        self.store.create(vehicle("Local", garage_id=garage["id"], garage_slot=1))
        source = Store(self.root / "source"); incoming = source.create(vehicle("Incoming"))
        incoming["data"].update(garage_id=garage["id"], garage_slot=2)
        document = self.store.export(); document["vehicles"] = [incoming]; document["garages"][0]["data"]["capacity"] = 2
        plan = transfers.preview(self.store, document)
        self.assertTrue(plan["validation_errors"])
        with self.assertRaises(m.GarageError): transfers.check(self.store, document, plan["token"], plan["decisions"])
        plan["decisions"]["garage/" + garage["id"]] = "use_incoming"
        self.assertTrue(transfers.check(self.store, document, plan["token"], plan["decisions"])["can_apply"])
        transfers.apply(self.store, document, plan["token"], plan["decisions"])
        self.assertEqual(collector.dashboard(self.store.list())["garages"][0]["reserved"], 2)

    def test_legacy_json_import_normalizes_nullable_links(self):
        _, records = legacy_database(self.root / "legacy")
        document = {"format": "leonida-garage", "version": 1, "collection_id": records[0]["origin"]["collection_id"], "exported_at": m.now(), "vehicles": records}
        plan = transfers.preview(self.store, document)
        transfers.apply(self.store, document, plan["token"], plan["decisions"])
        result = self.store.list()["vehicles"][0]
        self.assertEqual(result["id"], records[0]["id"])
        self.assertIsNone(result["data"]["garage_id"])
        self.assertEqual(result["revision"], 1)

    def test_queries_dashboard_and_stable_pagination(self):
        garage, model = self.garage(), self.catalog("Straße")
        for index in range(9):
            self.store.create(vehicle(f"Car {index}", tags=["Rare"], favorite=index == 2, archived=index == 8, catalog_id=model["id"],
                                      garage_id=garage["id"] if index == 0 else None, garage_slot=1 if index == 0 else None))
        result = collector.query(self.store.list(), {"q": "STRASSE", "tag": "rare", "sort": "name", "page_size": "3", "page": "2"})
        self.assertEqual(result["total"], 8); self.assertEqual([v["data"]["name"] for v in result["vehicles"]], ["Car 3", "Car 4", "Car 5"])
        self.assertEqual(collector.query(self.store.list(), {"garage": "unallocated", "archived": "true"})["total"], 8)
        self.assertEqual(collector.query(self.store.list(), {"favorite": "true"})["total"], 1)
        dashboard = collector.dashboard(self.store.list()); self.assertEqual(dashboard["states"]["owned"], 9); self.assertEqual(dashboard["archived"], 1)
        for query in [{"page": "0"}, {"page_size": "101"}, {"favorite": "yes"}, {"sort": "native_speed"}, {"q": []}]:
            with self.subTest(query=query), self.assertRaises(m.GarageError): collector.query(self.store.list(), query)

    def test_configuration_compare_overlays_and_missing_fields(self):
        preset = {"id": m.new_id(), "name": "Weekend", "notes": "", "settings": {"paint": "red", "equipment": "touring"}}
        left = self.store.create(vehicle("Left", customization={"paint": "green", "wheels": "black"}, loadouts=[preset]))
        right = self.store.create(vehicle("Right", customization={"paint": "red", "wheels": "gold"}))
        result = collector.compare(self.store.list(), {"vehicle_id": left["id"], "loadout_id": preset["id"]}, {"vehicle_id": right["id"], "loadout_id": None})
        self.assertEqual(result["left"]["settings"]["wheels"], "black")
        self.assertEqual({row["path"] for row in result["diff"]}, {"settings.wheels", "settings.equipment"})
        self.assertFalse(result["native_action"])
        with self.assertRaises(m.GarageError): collector.compare(self.store.list(), {"vehicle_id": right["id"], "loadout_id": preset["id"]}, {"vehicle_id": left["id"], "loadout_id": None})

    def test_reviewed_edit_undo_retry_and_backup_recovery(self):
        record = self.store.create(vehicle(notes="first"))
        plan = reviews.preview(self.store, record["id"], {**record["data"], "notes": "second"}, 1)
        self.assertEqual(self.store.list()["vehicles"][0]["revision"], 1)
        reviews.apply(self.store, plan)
        sequence = self.store.history(record["id"])[-1]["sequence"]
        undo = reviews.preview(self.store, record["id"], action="undo", source_sequence=sequence)
        result = reviews.apply(self.store, undo)
        self.assertEqual(result["vehicle"]["data"]["notes"], "first")
        self.assertTrue(Path(result["backup_path"]).exists())
        self.assertTrue(reviews.apply(self.store, undo)["replayed"])
        self.assertEqual(self.store.history(record["id"])[0]["action"], "undo")
        backup = self.store.backup()["path"]; recovered = self.root / "undo-recovered"; Store.restore(backup, recovered)
        self.assertTrue(reviews.apply(Store(recovered), undo)["replayed"])

    def test_stale_or_tampered_review_cannot_apply(self):
        record = self.store.create(vehicle())
        plan = reviews.preview(self.store, record["id"], {**record["data"], "notes": "reviewed"}, 1)
        tampered = copy.deepcopy(plan); tampered["data"]["notes"] = "changed after review"
        with self.assertRaises(m.GarageError): reviews.apply(self.store, tampered)
        self.garage()
        with self.assertRaises(m.GarageError): reviews.apply(self.store, plan)
        self.assertEqual(self.store.list()["vehicles"][0]["data"]["notes"], "")

    def test_undo_cannot_steal_now_occupied_slot(self):
        garage = self.garage()
        record = self.store.create(vehicle(garage_id=garage["id"], garage_slot=1))
        sequence = self.store.history(record["id"])[0]["sequence"]
        self.store.update(record["id"], {**record["data"], "garage_slot": 2}, 1)
        self.store.create(vehicle("Occupant", garage_id=garage["id"], garage_slot=1))
        with self.assertRaises(m.GarageError): reviews.preview(self.store, record["id"], action="undo", source_sequence=sequence)

    def test_read_only_reconciliation_explicit_decisions_and_staleness(self):
        fixture = observations()
        self.store.create(vehicle(external_refs=[{"namespace": "example.synthetic", "profile": "demo", "save_slot": "slot-1", "key": "stable-1"}]))
        before = self.store.list(); plan = preview_observations(self.store, fixture)
        self.assertEqual(plan["rows"][0]["review_status"], "conflict")
        report = review_observations(self.store, fixture, plan["token"], plan["decisions"])
        self.assertFalse(report["mutation_available"]); self.assertEqual(self.store.list(), before)
        invalid = {key: "apply_native" for key in plan["decisions"]}
        with self.assertRaises(m.GarageError): review_observations(self.store, fixture, plan["token"], invalid)
        self.garage()
        with self.assertRaises(m.GarageError): review_observations(self.store, fixture, plan["token"], plan["decisions"])

    def test_history_byte_budget_keeps_exact_paging(self):
        record = self.store.create(vehicle(notes="first"))
        self.store.update(record["id"], {**record["data"], "notes": "second"}, 1)
        with mock.patch("leonida_garage.store.HISTORY_BUDGET", 10):
            first = self.store.history(record["id"])
            second = self.store.history(record["id"], offset=len(first))
        self.assertEqual(len(first), 1); self.assertEqual(len(second), 1)
        self.assertEqual([first[0]["after"]["revision"], second[0]["after"]["revision"]], [2,1])

    def test_dashboard_tags_group_like_case_insensitive_search(self):
        self.store.create(vehicle("One", tags=["Rare"]))
        self.store.create(vehicle("Two", tags=["rare"]))
        self.assertEqual(collector.dashboard(self.store.list())["tags"][0]["count"], 2)

    def test_history_cursor_is_stable_across_new_edits(self):
        record = self.store.create(vehicle(notes="first"))
        second = self.store.update(record["id"], {**record["data"], "notes": "second"}, 1)
        page = self.store.history(record["id"], limit=1)
        self.store.update(record["id"], {**second["data"], "notes": "third"}, 2)
        older = self.store.history(record["id"], before_sequence=page[-1]["sequence"])
        self.assertEqual([event["after"]["revision"] for event in older], [1])


class MigrationTests(unittest.TestCase):
    def setUp(self): self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
    def tearDown(self): self.temp.cleanup()

    def test_dry_run_and_real_cli_migration_preserve_ids_history(self):
        path, original = legacy_database(self.root / "legacy", 5)
        raw = path.read_bytes()
        report = migration.migrate_directory(path.parent)
        self.assertTrue(report["dry_run"]); self.assertEqual(path.read_bytes(), raw); self.assertFalse((path.parent / "backups").exists())
        with self.assertRaises(m.GarageError) as error: Store(path.parent)
        self.assertEqual(error.exception.code, "migration_required")
        command = [sys.executable, "-m", "leonida_garage", "--data-dir", str(path.parent), "migrate", "--apply"]
        result = subprocess.run(command, cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = json.loads(result.stdout); self.assertTrue(Path(result["backup_path"]).is_file())
        store = Store(path.parent); self.assertEqual(store.status()["schema_version"], 2)
        self.assertEqual({r["id"] for r in store.list()["vehicles"]}, {r["id"] for r in original})
        for record in original:
            self.assertEqual([e["after"]["revision"] for e in store.history(record["id"])], [2, 1])
            self.assertIsNone(store.history(record["id"])[0]["after"]["data"]["catalog_id"])
        self.assertFalse(migration.migrate_directory(path.parent, True)["changed"])

    def test_failed_migration_rolls_back_ddl_and_data(self):
        path, records = legacy_database(self.root / "legacy")
        def fail(connection):
            connection.execute("CREATE TABLE resources (value TEXT)")
            connection.execute("UPDATE vehicles SET snapshot='invalid'")
            raise sqlite3.OperationalError("simulated failed storage")
        with mock.patch.object(migration, "upgrade", side_effect=fail), self.assertRaises(sqlite3.OperationalError): migration.migrate_directory(path.parent, True)
        self.assertEqual(Store.inspect_file(path)["schema_version"], 1)
        with sqlite3.connect(path) as conn:
            self.assertEqual(set(dict(conn.execute("SELECT name,sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'"))), set(LEGACY_SCHEMA))
        migration.migrate_directory(path.parent, True)
        self.assertEqual(Store(path.parent).list()["vehicles"][0]["id"], records[0]["id"])

    def test_corrupt_legacy_history_rejected_before_backup_or_mutation(self):
        path, _ = legacy_database(self.root / "legacy")
        with sqlite3.connect(path) as conn: conn.execute("UPDATE events SET context='broken'")
        raw = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaises(m.GarageError): migration.migrate_directory(path.parent, True)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), raw)
        self.assertFalse((path.parent / "backups").exists())

    def test_legacy_backup_restore_then_explicit_upgrade(self):
        path, records = legacy_database(self.root / "legacy")
        destination = self.root / "recovered"
        report = Store.restore(path, destination)
        self.assertTrue(report["migration_required"])
        migration.migrate_directory(destination, True)
        self.assertEqual(Store(destination).list()["vehicles"][0]["id"], records[0]["id"])

    def test_empty_existing_database_is_never_silently_reset(self):
        directory = self.root / "empty"; directory.mkdir()
        path = directory / "garage.sqlite3"; path.write_bytes(b"")
        with self.assertRaises(m.GarageError) as error: Store(directory)
        self.assertEqual(error.exception.code, "corrupt_data")
        self.assertEqual(path.stat().st_size, 0)

    def test_overflowed_float_and_invalid_fingerprint_reject_cleanly(self):
        with self.assertRaises(m.GarageError): m.strict_json(b'{"number":1e9999}')
        with self.assertRaises(m.GarageError): m.strict_json(b'{"\\ud800":"unknown invalid key"}')
        with self.assertRaises(m.GarageError): m.strict_json(b'["\\ud800"]')
        with self.assertRaises(m.GarageError): m.fingerprint({"invalid": "\ud800"})

    def test_corrupt_receipt_counts_reject_recovery(self):
        store = Store(self.root / "data")
        record = store.create(vehicle())
        document = store.export(); plan = transfers.preview(store, document)
        transfers.apply(store, document, plan["token"], plan["decisions"])
        backup = store.backup()["path"]
        with sqlite3.connect(backup) as conn:
            key, raw = conn.execute("SELECT receipt_key,result FROM receipts").fetchone()
            result = json.loads(raw); result["added"] = -1
            conn.execute("UPDATE receipts SET result=? WHERE receipt_key=?", (json.dumps(result), key))
        with self.assertRaises(m.GarageError): Store.restore(backup, self.root / "bad-receipt")
        self.assertEqual(store.list()["vehicles"], [record])

    def test_primary_logical_corruption_refuses_startup_and_cached_replay(self):
        store = Store(self.root / "data")
        record = store.create(vehicle())
        document = store.export(); plan = transfers.preview(store, document)
        transfers.apply(store, document, plan["token"], plan["decisions"])
        backup = store.backup()["path"]
        with sqlite3.connect(store.path) as conn: conn.execute("UPDATE receipts SET result='[]'")
        before = store.path.read_bytes()
        with self.assertRaises(m.GarageError): Store(store.directory)
        with self.assertRaises(m.GarageError): transfers.apply(store, document, plan["token"], plan["decisions"])
        self.assertEqual(store.path.read_bytes(), before)
        recovered = self.root / "healthy"; Store.restore(backup, recovered)
        self.assertEqual(Store(recovered).list()["vehicles"], [record])
        with sqlite3.connect(store.path) as conn: conn.execute("UPDATE events SET context='broken'")
        with self.assertRaises(m.GarageError): Store(store.directory)
