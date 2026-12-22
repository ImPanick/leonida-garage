"""Review complete resource/vehicle imports; commit chosen changes atomically."""
from . import model as m
from .collector import CandidateIndex
from .schema import validate_receipt
from .store import Store


def digest(value):
    return m.fingerprint(value)


def entries(document):
    for kind, key in (("garage", "garages"), ("catalog", "catalog"), ("vehicle", "vehicles")):
        for record in document[key]:
            yield kind, record, record["id"] if kind == "vehicle" else kind + "/" + record["id"]


def operations_for(conn, document, plan, decisions):
    if not isinstance(decisions, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in decisions.items()):
        m.fail("Decisions must map review keys to allowed actions")
    if set(decisions) != set(plan["decisions"]):
        m.fail("Provide exactly one decision for every preview item")
    source_map = {key: (kind, record) for kind, record, key in entries(document)}
    operations, skipped, at = [], 0, m.now()
    for item in plan["items"]:
        choice = decisions[item["decision_key"]]
        if choice not in item["allowed"]: m.fail(f"Decision {choice} is not allowed for {item['status']}")
        if choice in ("skip", "keep_local"):
            skipped += 1
            continue
        kind, source = source_map[item["decision_key"]]
        before = (Store.get_record(conn, source["id"]) if kind == "vehicle" else Store.get_resource(conn, kind, source["id"])) if choice == "use_incoming" else None
        after = {**source, "revision": before["revision"] + 1 if before else 1, "updated_at": at,
                 "created_at": before["created_at"] if before else source["created_at"],
                 "origin": before["origin"] if before else source["origin"]}
        operations.append((kind, before, after, source))
    Store.assert_capacity(conn, [after for kind, _, after, _ in operations if kind == "vehicle"],
                          [(kind, after) for kind, _, after, _ in operations if kind != "vehicle"])
    return operations, skipped


def plan_for(conn, document):
    meta = Store.metadata(conn)
    local = {r["id"]: r for r in Store.records(conn)}
    resources = {kind: {r["id"]: r for r in Store.resources(conn, kind)} for kind in m.RESOURCE_LIMITS}
    refs = {m.ref_key(ref): r["id"] for r in local.values() for ref in r["data"]["external_refs"]}
    index = CandidateIndex([*local.values(), *document["vehicles"]])
    items, decisions = [], {}
    for kind, record, key in entries(document):
        identifier = record["id"]
        before = local.get(identifier) if kind == "vehicle" else resources[kind].get(identifier)
        clashes, possible = [], []
        if kind == "vehicle":
            clashes = sorted({refs[m.ref_key(ref)] for ref in record["data"]["external_refs"] if m.ref_key(ref) in refs and refs[m.ref_key(ref)] != identifier})
            possible = index.find(record["data"], identifier)
        else:
            other_kind = "catalog" if kind == "garage" else "garage"
            if identifier in resources[other_kind]: clashes.append(identifier)
            for other in resources[kind].values():
                if other["id"] != identifier and other["data"]["name"].casefold() == record["data"]["name"].casefold() and (kind == "garage" or other["data"]["manufacturer"].casefold() == record["data"]["manufacturer"].casefold()):
                    clashes.append(other["id"])
        changes = m.diff(before["data"], record["data"]) if before else []
        if clashes: status, allowed, default = "identity_collision", ["skip"], "skip"
        elif before and not changes: status, allowed, default = "unchanged", ["skip"], "skip"
        elif before: status, allowed, default = "conflict", ["keep_local", "use_incoming"], "keep_local"
        elif possible: status, allowed, default = "possible_duplicate", ["skip", "add"], "skip"
        else: status, allowed, default = "new", ["skip", "add"], "add"
        items.append({"id": identifier, "kind": kind, "decision_key": key, "name": record["data"]["name"], "status": status,
                      "allowed": allowed, "diff": changes, "identity_collisions": clashes, "possible_duplicates": possible,
                      "incoming": record, "possible_duplicate_examples_limit": 5, "local_revision": before["revision"] if before else None})
        decisions[key] = default
    result = {**meta, "token": digest({"document": document, **meta}), "file_digest": digest(document), "items": items, "decisions": decisions,
              "notice": "User claims only. Skipped garage/catalog dependencies may block allocations; validate all choices together."}
    try:
        operations_for(conn, document, result, decisions)
        result["validation_errors"] = []
    except m.GarageError as exc:
        result["validation_errors"] = [{"error": exc.code, "message": str(exc), "details": exc.details}]
    return result


def preview(store, raw_document):
    document = m.document(raw_document)
    with store.connection() as conn:
        conn.execute("BEGIN")
        return plan_for(conn, document)


def check(store, raw_document, token, decisions):
    document = m.document(raw_document)
    with store.connection() as conn:
        conn.execute("BEGIN")
        plan = plan_for(conn, document)
        if token != plan["token"]: raise m.GarageError("Collection or file changed; preview again", "stale_preview", 409)
        operations, skipped = operations_for(conn, document, plan, decisions)
        return {"can_apply": True, "changes": len(operations), "skipped": skipped, "generation": plan["generation"]}


def apply(store, raw_document, token, decisions):
    document = m.document(raw_document)
    token = m.string(token, "preview token", 64, empty=False)
    if not isinstance(decisions, dict): m.fail("Decisions must be an object")
    key = digest({"token": token, "decisions": decisions})
    with store.write() as conn:
        receipt = conn.execute("SELECT result FROM receipts WHERE receipt_key=?", (key,)).fetchone()
        if receipt:
            previous = validate_receipt(receipt[0], key)
            if previous.get("file_digest") != digest(document): raise m.GarageError("File differs from reviewed import", "stale_preview", 409)
            return {**previous, "replayed": True}
        plan = plan_for(conn, document)
        if token != plan["token"]: raise m.GarageError("Collection or import file changed; preview again before applying", "stale_preview", 409)
        operations, skipped = operations_for(conn, document, plan, decisions)
        backup = store.backup() if operations else None
        for kind, before, after, source in operations:
            context = {"kind": "import", "source_collection_id": document["collection_id"], "file_digest": plan["file_digest"],
                       "source_revision": source["revision"], "source_origin_claim": source["origin"], "ownership_basis": "unverified imported manual claim"}
            if kind == "vehicle": Store.put(conn, before, after, "import", context)
            else: Store.put_resource(conn, kind, before, after, "import", context)
        Store.index_references(conn, [after for kind, _, after, _ in operations if kind == "vehicle"])
        Store.bump(conn)
        result = {"added": sum(kind == "vehicle" and before is None for kind, before, _, _ in operations),
                  "updated": sum(kind == "vehicle" and before is not None for kind, before, _, _ in operations),
                  "resources_added": sum(kind != "vehicle" and before is None for kind, before, _, _ in operations),
                  "resources_updated": sum(kind != "vehicle" and before is not None for kind, before, _, _ in operations),
                  "skipped": skipped, "receipt": key, "file_digest": plan["file_digest"], "replayed": False,
                  "backup_path": backup["path"] if backup else None}
        conn.execute("INSERT INTO receipts VALUES (?,?,?)", (key, m.now(), m.canonical(result)))
        return result
