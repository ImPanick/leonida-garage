"""Bounded, strict data validation shared by every entry point."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import re
import unicodedata
import uuid

MAX_BYTES = 4 * 1024 * 1024
MAX_VEHICLES = 2000
MAX_COLLECTION_BYTES = 3 * 1024 * 1024
STATES = ("owned", "observed", "desired")
DATA_KEYS = {"name", "model", "state", "plate", "favorite", "archived", "tags", "notes",
             "customization", "loadouts", "active_loadout_id", "external_refs",
             "catalog_id", "variant_id", "garage_id", "garage_slot"}
LEGACY_DATA_KEYS = DATA_KEYS - {"catalog_id", "variant_id", "garage_id", "garage_slot"}
RESOURCE_LIMITS = {"garage": 100, "catalog": 500}


class GarageError(Exception):
    def __init__(self, message, code="invalid_input", status=400, details=None):
        super().__init__(message)
        self.code, self.status, self.details = code, status, details


def fail(message):
    raise GarageError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(value):
    try:
        return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()
    except (ValueError, TypeError, RecursionError):
        fail("Invalid content for a review fingerprint")


def strict_json(raw, maximum=MAX_BYTES):
    if isinstance(raw, str):
        try:
            raw = raw.encode("utf-8")
        except UnicodeError:
            fail("JSON must be valid UTF-8")
    if len(raw) > maximum:
        raise GarageError("File/request exceeds its size limit", "too_large", 413)

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                fail(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def finite_float(value):
        result = float(value)
        if not math.isfinite(result): fail("Nonfinite JSON numbers are not allowed")
        return result

    try:
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_float=finite_float,
                            parse_constant=lambda _: fail("Nonfinite JSON numbers are not allowed"))
        pending = [result]
        while pending:
            item = pending.pop()
            if isinstance(item, str): item.encode("utf-8")
            elif isinstance(item, dict): pending.extend(item.keys()); pending.extend(item.values())
            elif isinstance(item, list): pending.extend(item)
        return result
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise GarageError("Invalid UTF-8 JSON") from exc


def object_keys(value, allowed, required=()):
    if not isinstance(value, dict):
        fail("Expected an object")
    if set(value) - set(allowed):
        fail("Unknown fields: " + ", ".join(sorted(set(value) - set(allowed))))
    if set(required) - set(value):
        fail("Missing fields: " + ", ".join(sorted(set(required) - set(value))))


def string(value, label, maximum, *, empty=True, multiline=False):
    if not isinstance(value, str):
        fail(f"{label} must be text")
    value = unicodedata.normalize("NFC", value).strip()
    if len(value) > maximum or (not empty and not value):
        fail(f"{label} must contain {'0' if empty else '1'}–{maximum} characters")
    if any(ord(c) < 32 and not (multiline and c in "\n\t\r") for c in value):
        fail(f"{label} contains control characters")
    try:
        value.encode("utf-8")
    except UnicodeError:
        fail(f"{label} contains invalid Unicode")
    return value


def uid(value):
    if not isinstance(value, str):
        fail("IDs must be canonical UUID strings")
    try:
        if str(uuid.UUID(value)) != value:
            fail("IDs must be canonical lowercase UUID strings")
    except ValueError:
        fail("Invalid UUID")
    return value


def new_id():
    return str(uuid.uuid4())


def integer(value, label, minimum=1, maximum=2**53 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        fail(f"{label} must be an integer between {minimum} and {maximum}")
    return value


def timestamp(value):
    value = string(value, "timestamp", 40, empty=False)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            fail("Timestamp needs a timezone")
    except ValueError:
        fail("Invalid timestamp")
    return value


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def settings(value):
    if not isinstance(value, dict) or len(value) > 40:
        fail("Settings must be an object with at most 40 text fields")
    output = {}
    for key, val in value.items():
        key = string(key, "setting name", 80, empty=False)
        if key in output:
            fail("Duplicate normalized setting name")
        output[key] = string(val, "setting value", 1000, multiline=True)
    return output


def external_ref(value):
    keys = {"namespace", "profile", "save_slot", "key"}
    object_keys(value, keys, keys)
    result = {key: string(value[key], key, 200 if key == "key" else 120, empty=False) for key in keys}
    if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", result["namespace"]):
        fail("Reference namespace must use lowercase letters, numbers, dot, underscore or hyphen")
    if result["namespace"] in {"plate", "handle", "entity_handle"}:
        fail("Plates and transient handles are not durable external identities")
    return result


def ref_key(ref):
    return tuple(ref[key] for key in ("namespace", "profile", "save_slot", "key"))


def data(value, *, complete=False, legacy=False):
    allowed = LEGACY_DATA_KEYS if legacy else DATA_KEYS
    object_keys(value, allowed, allowed if complete else {"name"})
    defaults = dict(model="", state="desired", plate="", favorite=False, archived=False,
                    tags=[], notes="", customization={}, loadouts=[], active_loadout_id=None, external_refs=[],
                    catalog_id=None, variant_id=None, garage_id=None, garage_slot=None)
    defaults.update(value)
    result = {}
    for key, limit in (("name", 120), ("model", 120), ("plate", 32), ("notes", 20000)):
        result[key] = string(defaults[key], key, limit, empty=key != "name", multiline=key == "notes")
    if defaults["state"] not in STATES:
        fail("State must be owned, observed or desired")
    result["state"] = defaults["state"]
    for key in ("favorite", "archived"):
        if type(defaults[key]) is not bool:
            fail(f"{key} must be a boolean")
        result[key] = defaults[key]
    if not isinstance(defaults["tags"], list) or len(defaults["tags"]) > 20:
        fail("Use at most 20 tags")
    result["tags"] = [string(tag, "tag", 40, empty=False) for tag in defaults["tags"]]
    if any("," in tag for tag in result["tags"]):
        fail("Tag names cannot contain commas")
    if len(set(tag.casefold() for tag in result["tags"])) != len(result["tags"]):
        fail("Tags must be unique")
    result["customization"] = settings(defaults["customization"])
    if not isinstance(defaults["loadouts"], list) or len(defaults["loadouts"]) > 20:
        fail("Use at most 20 loadouts per vehicle")
    result["loadouts"] = []
    ids, names = set(), set()
    for preset in defaults["loadouts"]:
        object_keys(preset, {"id", "name", "notes", "settings"}, {"id", "name", "notes", "settings"})
        item = {"id": uid(preset["id"]), "name": string(preset["name"], "loadout name", 80, empty=False),
                "notes": string(preset["notes"], "loadout notes", 2000, multiline=True),
                "settings": settings(preset["settings"])}
        if item["id"] in ids or item["name"].casefold() in names:
            fail("Loadout IDs and names must be unique within a vehicle")
        ids.add(item["id"])
        names.add(item["name"].casefold())
        result["loadouts"].append(item)
    active = defaults["active_loadout_id"]
    if active is not None and uid(active) not in ids:
        fail("Active loadout must refer to a loadout in this vehicle")
    result["active_loadout_id"] = active
    refs = defaults["external_refs"]
    if not isinstance(refs, list) or len(refs) > 10:
        fail("Use at most 10 external references")
    result["external_refs"] = [external_ref(ref) for ref in refs]
    if len({ref_key(ref) for ref in result["external_refs"]}) != len(refs):
        fail("Duplicate external reference")
    for key in ("catalog_id", "variant_id", "garage_id"):
        result[key] = uid(defaults[key]) if defaults[key] is not None else None
    if result["variant_id"] and not result["catalog_id"]:
        fail("A variant requires its catalog model")
    slot = defaults["garage_slot"]
    result["garage_slot"] = integer(slot, "garage slot", 1, 500) if slot is not None else None
    if bool(result["garage_id"]) != (slot is not None):
        fail("Garage and numbered slot must be set together")
    if result["garage_id"] and result["state"] != "owned":
        fail("Only manually owned vehicles can reserve garage slots")
    return result


def snapshot(value, *, legacy=False):
    keys = {"id", "revision", "created_at", "updated_at", "origin", "data"}
    object_keys(value, keys, keys)
    origin = value["origin"]
    object_keys(origin, {"collection_id", "vehicle_id", "kind"}, {"collection_id", "vehicle_id", "kind"})
    if origin["kind"] not in ("manual", "import"):
        fail("Unknown origin kind")
    return {"id": uid(value["id"]), "revision": integer(value["revision"], "revision"),
            "created_at": timestamp(value["created_at"]), "updated_at": timestamp(value["updated_at"]),
            "origin": {"collection_id": uid(origin["collection_id"]), "vehicle_id": uid(origin["vehicle_id"]),
                       "kind": origin["kind"]}, "data": data(value["data"], complete=True, legacy=legacy)}


def resource_data(kind, value, *, complete=False):
    if not isinstance(kind, str) or kind not in RESOURCE_LIMITS:
        fail("Resource kind must be garage or catalog")
    keys = {"name", "notes", "archived"} | ({"capacity", "location"} if kind == "garage" else {"manufacturer", "variants", "tags"})
    object_keys(value, keys, keys if complete else {"name"})
    result = {"name": string(value["name"], "name", 120, empty=False),
              "notes": string(value.get("notes", ""), "notes", 10000, multiline=True), "archived": value.get("archived", False)}
    if type(result["archived"]) is not bool:
        fail("archived must be boolean")
    if kind == "garage":
        result["capacity"] = integer(value.get("capacity", 1), "capacity", 1, 500)
        result["location"] = string(value.get("location", ""), "location", 200)
    else:
        result["manufacturer"] = string(value.get("manufacturer", ""), "manufacturer", 120)
        result["tags"] = data({"name": "validation", "tags": value.get("tags", [])})["tags"]
        variants = value.get("variants", [])
        if not isinstance(variants, list) or len(variants) > 50:
            fail("Use at most 50 variants per catalog model")
        result["variants"], ids, names = [], set(), set()
        for variant in variants:
            object_keys(variant, {"id", "name", "description", "archived"}, {"id", "name", "description", "archived"})
            item = {"id": uid(variant["id"]), "name": string(variant["name"], "variant name", 120, empty=False),
                    "description": string(variant["description"], "variant description", 2000, multiline=True), "archived": variant["archived"]}
            if type(item["archived"]) is not bool or item["id"] in ids or item["name"].casefold() in names:
                fail("Variant IDs/names must be unique and archived must be boolean")
            ids.add(item["id"]); names.add(item["name"].casefold())
            result["variants"].append(item)
    return result


def resource_snapshot(kind, value):
    keys = {"id", "revision", "created_at", "updated_at", "origin", "data"}
    object_keys(value, keys, keys)
    origin = value["origin"]
    object_keys(origin, {"kind", "collection_id", "record_id"}, {"kind", "collection_id", "record_id"})
    if origin["kind"] not in ("manual", "import"):
        fail("Unknown origin kind")
    return {"id": uid(value["id"]), "revision": integer(value["revision"], "revision"),
            "created_at": timestamp(value["created_at"]), "updated_at": timestamp(value["updated_at"]),
            "origin": {"kind": origin["kind"], "collection_id": uid(origin["collection_id"]), "record_id": uid(origin["record_id"])},
            "data": resource_data(kind, value["data"], complete=True)}


def document(value):
    if not isinstance(value, dict):
        fail("Expected a collection object")
    version = value.get("version")
    keys = {"format", "version", "collection_id", "exported_at", "vehicles"} | ({"garages", "catalog"} if version == 2 else set())
    object_keys(value, keys, keys)
    if value["format"] != "leonida-garage" or type(version) is not int or version not in (1, 2):
        fail("Unsupported collection format/version")
    if not isinstance(value["vehicles"], list) or len(value["vehicles"]) > MAX_VEHICLES:
        fail(f"A collection import supports at most {MAX_VEHICLES} vehicles")
    result = {"format": value["format"], "version": 2, "collection_id": uid(value["collection_id"]),
              "exported_at": timestamp(value["exported_at"]), "vehicles": [snapshot(v, legacy=version == 1) for v in value["vehicles"]]}
    for kind, key in (("garage", "garages"), ("catalog", "catalog")):
        records = value.get(key, [])
        if not isinstance(records, list) or len(records) > RESOURCE_LIMITS[kind]:
            fail(f"Too many {kind} records")
        result[key] = [resource_snapshot(kind, record) for record in records]
    resource_ids = [record["id"] for key in ("garages", "catalog") for record in result[key]]
    if len(resource_ids) != len(set(resource_ids)):
        fail("Duplicate resource IDs in import")
    ids, refs = set(), set()
    for vehicle in result["vehicles"]:
        if vehicle["id"] in ids:
            fail("Duplicate vehicle ID in import")
        ids.add(vehicle["id"])
        for ref in vehicle["data"]["external_refs"]:
            if ref_key(ref) in refs:
                fail("Duplicate external identity in import")
            refs.add(ref_key(ref))
    return result


def diff(before, after, path="data"):
    """Field-level object diff; lists are shown together to preserve order/meaning."""
    if isinstance(before, dict) and isinstance(after, dict):
        result = []
        for key in sorted(set(before) | set(after)):
            if key not in before or key not in after:
                result.append({"path": f"{path}.{key}", "before": before.get(key), "after": after.get(key)})
            else:
                result.extend(diff(before[key], after[key], f"{path}.{key}"))
        return result
    return [] if before == after else [{"path": path, "before": before, "after": after}]
