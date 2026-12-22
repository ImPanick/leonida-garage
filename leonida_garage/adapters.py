"""Read-only observation contract. This release accepts synthetic fixtures only."""
from typing import Mapping, Protocol

from . import model as m

CAPABILITIES = {"read_vehicles", "stable_vehicle_identity", "profile_identity", "save_slot_identity"}


class ReadOnlyGarageAdapter(Protocol):
    """Future boundary, deliberately without a write/apply/spawn/save method."""
    def describe(self) -> Mapping: ...
    def read_snapshot(self) -> Mapping: ...


def preview_observations(store, value):
    keys = {"contract", "version", "source_kind", "adapter", "context", "vehicles"}
    m.object_keys(value, keys, keys)
    if value["contract"] != "leonida-garage-observations" or type(value["version"]) is not int or value["version"] != 1:
        m.fail("Unsupported observation contract")
    adapter = value["adapter"]
    adapter_keys = {"id", "version", "target_build", "identity_scheme", "capabilities", "native_support"}
    m.object_keys(adapter, adapter_keys, adapter_keys)
    context = value["context"]
    context_keys = {"mode", "profile", "save_slot", "snapshot_id", "observed_at"}
    m.object_keys(context, context_keys, context_keys)
    if value["source_kind"] != "synthetic" or adapter["native_support"] is not False:
        raise m.GarageError("Native adapters are unavailable in this release; only synthetic fixture previews are supported",
                            "capability_gated", 409)
    if context["mode"] != "offline":
        raise m.GarageError("Online or unknown mode is unsupported", "capability_gated", 409)
    capabilities = adapter["capabilities"]
    if not isinstance(capabilities, list) or any(not isinstance(x, str) for x in capabilities) or set(capabilities) != CAPABILITIES or len(capabilities) != len(CAPABILITIES):
        m.fail("All four scoped read-only identity capabilities must be declared exactly once")
    namespace = m.string(adapter["id"], "adapter id", 80, empty=False)
    for key in ("version", "target_build", "identity_scheme"):
        m.string(adapter[key], key, 120, empty=False)
    m.uid(context["snapshot_id"])
    m.timestamp(context["observed_at"])
    if not isinstance(value["vehicles"], list) or len(value["vehicles"]) > m.MAX_VEHICLES:
        m.fail("Invalid observation count")
    collection = store.list()
    index = {m.ref_key(ref): vehicle for vehicle in collection["vehicles"] for ref in vehicle["data"]["external_refs"]}
    seen, rows = set(), []
    for item in value["vehicles"]:
        item_keys = {"key", "name", "model", "ownership", "settings"}
        m.object_keys(item, item_keys, item_keys)
        ref = m.external_ref({"namespace": namespace, "profile": context["profile"], "save_slot": context["save_slot"], "key": item["key"]})
        if m.ref_key(ref) in seen:
            m.fail("Duplicate scoped identity in observation snapshot")
        seen.add(m.ref_key(ref))
        if item["ownership"] not in ("owned", "observed", "unknown"):
            m.fail("Invalid observation ownership claim")
        observed = {"name": m.string(item["name"], "name", 120, empty=False),
                    "model": m.string(item["model"], "model", 120), "customization": m.settings(item["settings"])}
        local = index.get(m.ref_key(ref))
        changes = m.diff({key: local["data"][key] for key in observed}, observed) if local else []
        decision_key = m.fingerprint(ref)
        rows.append({"external_ref": ref, "status": "matched" if local else "unmatched",
                     "review_status": "conflict" if local and changes else "unchanged" if local else "unmatched",
                     "decision_key": decision_key,
                     "allowed": ["keep_local", "investigate", "acknowledge_difference"] if local and changes else ["acknowledge"] if local else ["leave_unlinked", "investigate"],
                     "local_vehicle_id": local["id"] if local else None,
                     "observed": observed, "unverified_ownership_claim": item["ownership"],
                     "diff": changes})
    result = {"synthetic_only": True, "native_verified": False, "mutation_available": False,
            "collection_generation": collection["generation"], "snapshot_id": context["snapshot_id"], "rows": rows,
            "notice": "Read-only synthetic comparison. No state is changed; missing vehicles never imply deletion or lost ownership."}
    result["decisions"] = {row["decision_key"]: row["allowed"][0] for row in rows}
    result["token"] = m.fingerprint({"snapshot": value, "collection_id": collection["collection_id"], "generation": collection["generation"]})
    return result


def review_observations(store, value, token, decisions):
    plan = preview_observations(store, value)
    if token != plan["token"]:
        raise m.GarageError("Observation snapshot or collection changed; compare again", "stale_preview", 409)
    if not isinstance(decisions, dict) or set(decisions) != set(plan["decisions"]):
        m.fail("Supply one explicit decision per observation row")
    for row in plan["rows"]:
        choice = decisions[row["decision_key"]]
        if choice not in row["allowed"]: m.fail("Invalid read-only reconciliation decision")
        row["decision"] = choice
    return {"format": "leonida-garage-read-only-review", "version": 1, "reviewed_at": m.now(), "rows": plan["rows"],
            "snapshot_id": plan["snapshot_id"], "collection_generation": plan["collection_generation"], "synthetic_only": True,
            "native_verified": False, "mutation_available": False, "notice": "Review report only; no ledger or game data was modified."}
