"""Preview/apply local edits and history undo, with stale checks and retry receipts."""
from . import model as m
from .store import Store
from .schema import validate_receipt


def plan_for(conn, identifier, payload=None, expected_revision=None, action="edit", source_sequence=None):
    before = Store.get_record(conn, identifier)
    if expected_revision is not None and before["revision"] != m.integer(expected_revision, "expected revision"):
        raise m.GarageError("Vehicle changed; reload before reviewing", "stale_revision", 409)
    if action == "undo":
        m.integer(source_sequence, "history sequence")
        row = conn.execute("SELECT after_snapshot FROM events WHERE vehicle_id=? AND seq=?", (identifier, source_sequence)).fetchone()
        if row is None: raise m.GarageError("History version does not belong to this vehicle", "not_found", 404)
        payload = m.snapshot(m.strict_json(row[0]))["data"]
    elif action != "edit" or source_sequence is not None:
        m.fail("Review action must be edit or undo with an exact history sequence")
    payload = m.data(payload, complete=True)
    proposed = {**before, "data": payload}
    Store.assert_capacity(conn, [proposed])
    meta = Store.metadata(conn)
    fields = {**meta, "id": before["id"], "expected_revision": before["revision"], "data": payload,
              "action": action, "source_sequence": source_sequence}
    return {**fields, "diff": m.diff(before["data"], payload), "token": m.fingerprint(fields)}


def preview(store, identifier, payload=None, expected_revision=None, action="edit", source_sequence=None):
    with store.connection() as conn:
        conn.execute("BEGIN")
        return plan_for(conn, identifier, payload, expected_revision, action, source_sequence)


def apply(store, value):
    allowed = {"id", "data", "expected_revision", "action", "source_sequence", "token", "diff", "generation", "collection_id"}
    m.object_keys(value, allowed, {"id", "data", "expected_revision", "action", "source_sequence", "token"})
    token = m.string(value["token"], "review token", 64, empty=False)
    request = {key: value[key] for key in ("id", "data", "expected_revision", "action", "source_sequence")}
    receipt_key = m.fingerprint({"type": "change", "token": token, "request": request})
    with store.write() as conn:
        row = conn.execute("SELECT result FROM receipts WHERE receipt_key=?", (receipt_key,)).fetchone()
        if row: return {**validate_receipt(row[0], receipt_key), "replayed": True}
        plan = plan_for(conn, **{"identifier": value["id"], "payload": value["data"], "expected_revision": value["expected_revision"],
                                "action": value["action"], "source_sequence": value["source_sequence"]})
        if plan["token"] != token or plan["data"] != m.data(value["data"], complete=True):
            raise m.GarageError("Review is stale or changed; preview again", "stale_preview", 409)
        before = Store.get_record(conn, value["id"])
        backup = store.backup() if plan["diff"] and value["action"] == "undo" else None
        after = {**before, "revision": before["revision"] + 1, "updated_at": m.now(), "data": plan["data"]} if plan["diff"] else before
        if plan["diff"]:
            Store.put(conn, before, after, value["action"], {"kind": "manual", "reviewed": True, "source_sequence": value["source_sequence"]})
            Store.index_references(conn, [after])
            Store.bump(conn)
        result = {"type": "change", "receipt": receipt_key, "vehicle": after, "replayed": False,
                  "backup_path": backup["path"] if backup else None, "changed": bool(plan["diff"])}
        conn.execute("INSERT INTO receipts VALUES (?,?,?)", (receipt_key, m.now(), m.canonical(result)))
        return result
