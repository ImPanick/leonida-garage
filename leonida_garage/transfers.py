"""Read-only previews, explicit conflict decisions and atomic import receipts."""
import hashlib
import json

from . import model as m
from .store import candidates, Store


def digest(value):
    return hashlib.sha256(m.canonical(value).encode("utf-8")).hexdigest()


def plan_for(conn, document):
    meta = Store.metadata(conn)
    local = {record["id"]: record for record in Store.records(conn)}
    refs = {m.ref_key(ref): record["id"] for record in local.values() for ref in record["data"]["external_refs"]}
    items, decisions = [], {}
    for record in document["vehicles"]:
        identifier = record["id"]
        before = local.get(identifier)
        clashes = sorted({refs[m.ref_key(ref)] for ref in record["data"]["external_refs"]
                          if m.ref_key(ref) in refs and refs[m.ref_key(ref)] != identifier})
        possible = candidates(record["data"], list(local.values()), identifier)
        # Also review lookalikes within this import, not only existing records.
        possible.extend(candidates(record["data"], document["vehicles"], identifier))
        possible = list({entry["id"]: entry for entry in possible}.values())[:5]
        changes = m.diff(before["data"], record["data"]) if before else []
        if clashes:
            status, allowed, default = "identity_collision", ["skip"], "skip"
        elif before and not changes:
            status, allowed, default = "unchanged", ["skip"], "skip"
        elif before:
            status, allowed, default = "conflict", ["keep_local", "use_incoming"], "keep_local"
        elif possible:
            status, allowed, default = "possible_duplicate", ["skip", "add"], "skip"
        else:
            status, allowed, default = "new", ["skip", "add"], "add"
        items.append({"id": identifier, "name": record["data"]["name"], "status": status,
                      "allowed": allowed, "diff": changes, "identity_collisions": clashes,
                      "possible_duplicates": possible, "incoming": record,
                      "possible_duplicate_examples_limit": 5,
                      "local_revision": before["revision"] if before else None})
        decisions[identifier] = default
    return {**meta, "token": digest({"document": document, **meta}), "file_digest": digest(document),
            "items": items, "decisions": decisions,
            "notice": "Owned is a manual claim. Source origin metadata is untrusted. No native saves are accessed."}


def preview(store, raw_document):
    document = m.document(raw_document)
    with store.connection() as conn:
        conn.execute("BEGIN")
        return plan_for(conn, document)


def apply(store, raw_document, token, decisions):
    document = m.document(raw_document)
    token = m.string(token, "preview token", 64, empty=False)
    if not isinstance(decisions, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in decisions.items()):
        m.fail("Decisions must map vehicle IDs to allowed actions")
    key = digest({"token": token, "decisions": decisions})
    with store.write() as conn:
        receipt = conn.execute("SELECT result FROM receipts WHERE receipt_key=?", (key,)).fetchone()
        if receipt:
            previous = json.loads(receipt[0])
            if previous["file_digest"] != digest(document):
                raise m.GarageError("File differs from the reviewed import", "stale_preview", 409)
            return {**previous, "replayed": True}
        plan = plan_for(conn, document)
        if token != plan["token"]:
            raise m.GarageError("Collection or import file changed; preview again before applying", "stale_preview", 409)
        if set(decisions) != set(plan["decisions"]):
            m.fail("Provide exactly one decision for every preview item")
        incoming = {record["id"]: record for record in document["vehicles"]}
        operations, skipped, at = [], 0, m.now()
        for item in plan["items"]:
            choice = decisions[item["id"]]
            if choice not in item["allowed"]:
                m.fail(f"Decision {choice} is not allowed for {item['status']}")
            if choice in {"skip", "keep_local"}:
                skipped += 1
                continue
            source = incoming[item["id"]]
            before = Store.get_record(conn, item["id"]) if choice == "use_incoming" else None
            after = {**source, "revision": before["revision"] + 1 if before else 1, "updated_at": at,
                     "created_at": before["created_at"] if before else source["created_at"],
                     "origin": before["origin"] if before else source["origin"]}
            operations.append((before, after, source))
        current_count = conn.execute("SELECT count(*) FROM vehicles").fetchone()[0]
        if current_count + sum(before is None for before, _, _ in operations) > m.MAX_VEHICLES:
            m.fail(f"Collection limit is {m.MAX_VEHICLES} vehicles")
        Store.assert_references(conn, [after for _, after, _ in operations])
        Store.assert_capacity(conn, [after for _, after, _ in operations])
        backup = store.backup() if operations else None
        for before, after, source in operations:
            Store.put(conn, before, after, "import", {"kind": "import", "source_collection_id": document["collection_id"],
                      "file_digest": plan["file_digest"], "source_revision": source["revision"],
                      "source_origin_claim": source["origin"], "ownership_basis": "unverified imported manual claim"})
        Store.index_references(conn, [after for _, after, _ in operations])
        # Even an all-skip decision is a review receipt; any other preview must now be refreshed.
        Store.bump(conn)
        result = {"added": sum(before is None for before, _, _ in operations),
                  "updated": sum(before is not None for before, _, _ in operations), "skipped": skipped,
                  "receipt": key, "file_digest": plan["file_digest"], "replayed": False}
        result["backup_path"] = backup["path"] if backup else None
        conn.execute("INSERT INTO receipts VALUES (?,?,?)", (key, at, m.canonical(result)))
        return result
