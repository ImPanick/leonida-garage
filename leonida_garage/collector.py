"""Collection invariants, bounded duplicate lookup and derived collector views."""
from collections import Counter, defaultdict

from . import model as m


def validate_collection(vehicles, garages=(), catalog=(), before=None):
    if len(vehicles) > m.MAX_VEHICLES or len(garages) > 100 or len(catalog) > 500:
        m.fail("Collection record limit exceeded")
    if len(m.canonical([vehicles, garages, catalog]).encode()) > m.MAX_COLLECTION_BYTES:
        m.fail("Collection exceeds the 3 MiB compact data limit")
    resource_ids = [r["id"] for r in [*garages, *catalog]]
    if len(resource_ids) != len(set(resource_ids)):
        m.fail("Resource IDs must be globally unique")
    garage_map, catalog_map = {r["id"]: r for r in garages}, {r["id"]: r for r in catalog}
    names = [r["data"]["name"].casefold() for r in garages]
    catalog_names = [(r["data"]["manufacturer"].casefold(), r["data"]["name"].casefold()) for r in catalog]
    if len(names) != len(set(names)) or len(catalog_names) != len(set(catalog_names)):
        raise m.GarageError("Garage names and manufacturer/model pairs must be unique, including archived records", "duplicate_resource", 409)
    variants = {}
    for record in catalog:
        for variant in record["data"]["variants"]:
            if variant["id"] in variants:
                m.fail("Variant UUID belongs to more than one model")
            variants[variant["id"]] = (record["id"], variant)
    slots, refs, vehicle_ids = {}, {}, set()
    for record in vehicles:
        identifier, data = record["id"], record["data"]
        if identifier in vehicle_ids:
            m.fail("Duplicate vehicle UUID")
        vehicle_ids.add(identifier)
        previous = before.get(identifier, {}).get("data", {}) if before is not None else None
        for ref in data["external_refs"]:
            key = m.ref_key(ref)
            if key in refs:
                raise m.GarageError("External identity already belongs to another vehicle", "duplicate_identity", 409,
                                    {"vehicle_ids": [refs[key], identifier]})
            refs[key] = identifier
        model_id, variant_id = data["catalog_id"], data["variant_id"]
        if model_id:
            model = catalog_map.get(model_id)
            if not model or (variant_id and (variant_id not in variants or variants[variant_id][0] != model_id)):
                raise m.GarageError("Vehicle catalog/variant reference is missing or belongs to another model", "catalog_conflict", 409, {"vehicle_id": identifier})
            changed = previous is not None and (previous.get("catalog_id"), previous.get("variant_id")) != (model_id, variant_id)
            if changed and (model["data"]["archived"] or (variant_id and variants[variant_id][1]["archived"])):
                raise m.GarageError("Archived models/variants cannot receive new vehicle links", "catalog_conflict", 409)
        garage_id, slot = data["garage_id"], data["garage_slot"]
        if garage_id:
            garage = garage_map.get(garage_id)
            if not garage or slot > garage["data"]["capacity"]:
                raise m.GarageError("Garage is missing or numbered slot exceeds capacity", "allocation_conflict", 409, {"vehicle_id": identifier})
            if previous is not None and (previous.get("garage_id"), previous.get("garage_slot")) != (garage_id, slot) and garage["data"]["archived"]:
                raise m.GarageError("Archived garages cannot receive new allocations", "allocation_conflict", 409)
            key = (garage_id, slot)
            if key in slots:
                raise m.GarageError("Garage slot is already reserved", "allocation_conflict", 409,
                                    {"garage_id": garage_id, "slot": slot, "vehicle_ids": [slots[key], identifier]})
            slots[key] = identifier


class CandidateIndex:
    def __init__(self, records):
        self.plates, self.models = defaultdict(list), defaultdict(list)
        for record in records:
            data = record["data"]
            if data["plate"]:
                self.plates[data["plate"].casefold()].append(record)
            if data["model"]:
                self.models[(data["name"].casefold(), data["model"].casefold())].append(record)

    def find(self, data, exclude=None):
        result, seen = [], set()
        for records, reason in ((self.plates.get(data["plate"].casefold(), ()), "matching plate (not an identity)"),
                                (self.models.get((data["name"].casefold(), data["model"].casefold()), ()), "matching name and model")):
            for record in records:
                if record["id"] == exclude or record["id"] in seen:
                    continue
                seen.add(record["id"])
                result.append({"id": record["id"], "name": record["data"]["name"], "reason": reason})
                if len(result) == 5:
                    return result
        return result


def dashboard(collection):
    vehicles, garages, catalog = collection["vehicles"], collection["garages"], collection["catalog"]
    states = Counter(record["data"]["state"] for record in vehicles)
    tags = Counter(tag.casefold() for record in vehicles for tag in record["data"]["tags"])
    tag_labels = {}
    for record in vehicles:
        for tag in record["data"]["tags"]: tag_labels.setdefault(tag.casefold(), tag)
    rows = []
    for garage in garages:
        allocated = [r for r in vehicles if r["data"]["garage_id"] == garage["id"]]
        used = {r["data"]["garage_slot"] for r in allocated}
        rows.append({"id": garage["id"], "name": garage["data"]["name"], "archived": garage["data"]["archived"],
                     "capacity": garage["data"]["capacity"], "reserved": len(used), "available": garage["data"]["capacity"] - len(used),
                     "next_free_slot": next((slot for slot in range(1, garage["data"]["capacity"] + 1) if slot not in used), None),
                     "allocations": [{"id": r["id"], "name": r["data"]["name"], "slot": r["data"]["garage_slot"], "archived": r["data"]["archived"]} for r in sorted(allocated, key=lambda r: r["data"]["garage_slot"])]})
    return {"total": len(vehicles), "states": {key: states[key] for key in m.STATES},
            "favorites": sum(r["data"]["favorite"] for r in vehicles), "archived": sum(r["data"]["archived"] for r in vehicles),
            "loadouts": sum(len(r["data"]["loadouts"]) for r in vehicles), "catalog_models": len(catalog),
            "variants": sum(len(r["data"]["variants"]) for r in catalog),
            "unallocated_owned": sum(r["data"]["state"] == "owned" and r["data"]["garage_id"] is None for r in vehicles),
            "tags": [{"name": tag_labels[name], "count": count} for name, count in sorted(tags.items(), key=lambda item: (-item[1], item[0]))],
            "garages": rows, "ownership_basis": "manual catalog claims; archived vehicles retain reservations"}


def query(collection, options):
    allowed = {"q", "state", "tag", "garage", "catalog", "favorite", "archived", "sort", "page", "page_size"}
    m.object_keys(options, allowed)
    for key, value in options.items():
        if not isinstance(value, str):
            m.fail(f"Query {key} must be text")
    for flag in ("favorite", "archived"):
        if options.get(flag, "false") not in ("true", "false"):
            m.fail(f"{flag} must be true or false")
    if options.get("state", "") not in ("", *m.STATES):
        m.fail("Invalid state filter")
    try:
        page, size = int(options.get("page", "1")), int(options.get("page_size", "40"))
    except ValueError:
        m.fail("Invalid pagination")
    m.integer(page, "page", 1, 100000); m.integer(size, "page_size", 1, 100)
    term = m.string(options.get("q", ""), "search", 200).casefold()
    tag = m.string(options.get("tag", ""), "tag filter", 40).casefold()
    models = {r["id"]: r["data"] for r in collection["catalog"]}
    rows = []
    for record in collection["vehicles"]:
        data = record["data"]; model = models.get(data["catalog_id"], {})
        variant = next((v["name"] for v in model.get("variants", []) if v["id"] == data["variant_id"]), "")
        if data["archived"] and options.get("archived") != "true": continue
        if options.get("favorite") == "true" and not data["favorite"]: continue
        if options.get("state") and data["state"] != options["state"]: continue
        if tag and tag not in [t.casefold() for t in data["tags"]]: continue
        if options.get("catalog") and data["catalog_id"] != options["catalog"]: continue
        garage = options.get("garage", "")
        if garage and ((garage == "unallocated" and data["garage_id"] is not None) or (garage != "unallocated" and data["garage_id"] != garage)): continue
        haystack = [data["name"], data["model"], data["plate"], data["notes"], *data["tags"], model.get("name", ""), model.get("manufacturer", ""), variant]
        if term and term not in " ".join(haystack).casefold(): continue
        rows.append(record)
    sort = options.get("sort", "favorite")
    if sort not in ("name", "favorite", "updated"):
        m.fail("Sort must be name, favorite or updated")
    rows.sort(key=lambda r: (r["data"]["name"].casefold(), r["id"]))
    if sort == "favorite": rows.sort(key=lambda r: not r["data"]["favorite"])
    if sort == "updated": rows.sort(key=lambda r: r["updated_at"], reverse=True)
    return {"vehicles": rows[(page-1)*size:page*size], "total": len(rows), "page": page, "page_size": size,
            "pages": max(1, (len(rows)+size-1)//size), "generation": collection["generation"]}


def compare(collection, left, right):
    records = {r["id"]: r for r in collection["vehicles"]}
    def configuration(selection):
        m.object_keys(selection, {"vehicle_id", "loadout_id"}, {"vehicle_id", "loadout_id"})
        record = records.get(m.uid(selection["vehicle_id"]))
        if record is None:
            raise m.GarageError("Comparison vehicle not found", "not_found", 404)
        settings, label = dict(record["data"]["customization"]), "Base customization"
        if selection["loadout_id"] is not None:
            preset = next((p for p in record["data"]["loadouts"] if p["id"] == m.uid(selection["loadout_id"])), None)
            if preset is None: m.fail("Comparison preset does not belong to this vehicle")
            settings.update(preset["settings"]); label = preset["name"]
        return {"vehicle_id": record["id"], "name": record["data"]["name"], "revision": record["revision"], "configuration": label, "settings": settings}
    a, b = configuration(left), configuration(right)
    return {"left": a, "right": b, "diff": m.diff(a["settings"], b["settings"], "settings"), "native_action": False,
            "notice": "Preset settings overlay base customization for comparison only."}
