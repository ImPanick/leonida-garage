"""Explicit file bridge for the original ViceHook sidecar; never calls a game API."""
from __future__ import annotations

import re
from . import model as m

MAX_BYTES = 768 * 1024
MAX_RECORDS, MAX_PRESETS, MAX_PARTS = 128, 12, 512
NAMESPACE = "leonida-garage.vicehook"
SCOPE = "sidecar-only-not-a-game-slot"
PREFIX = "vicehook."
FORMAT = "leonida-garage-gameplay"
RECORD_KEYS = {"id", "origin_profile_id", "revision", "name", "notes", "model", "state", "favorite", "captured_at", "updated_at", "parts", "presets"}


def text(value, label, maximum, empty=False):
    # Match the sidecar's one-line strings. The collector additionally normalizes NFC.
    result = m.string(value, label, maximum, empty=empty)
    if any(ord(c) == 127 for c in result): m.fail(f"{label} contains a control character")
    return result


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        m.fail("Gameplay timestamps require UTC seconds, for example 2026-01-01T12:00:00Z")
    return m.timestamp(value)


def model_key(value):
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9A-F]{16}", value) or int(value[2:], 16) == 0:
        m.fail("Gameplay model key must be a nonzero full64 uppercase hex string")
    return value


def parts(value):
    if not isinstance(value, list) or len(value) > MAX_PARTS:
        m.fail("Gameplay part list supports at most 512 entries")
    if any(not isinstance(part, str) or not re.fullmatch(r"0x[0-9A-F]{8}", part) or int(part[2:], 16) == 0 for part in value):
        m.fail("Gameplay part keys must be nonzero uint32 uppercase hex strings")
    if value != sorted(set(value)):
        m.fail("Gameplay parts must be sorted and unique")
    return list(value)


def record(value):
    m.object_keys(value, RECORD_KEYS, RECORD_KEYS)
    if value["state"] not in m.STATES: m.fail("Gameplay state is a manual owned/observed/desired claim")
    if type(value["favorite"]) is not bool: m.fail("Gameplay favorite must be boolean")
    presets = value["presets"]
    if not isinstance(presets, list) or len(presets) > MAX_PRESETS: m.fail("Gameplay supports at most 12 presets per record")
    clean = []
    for preset in presets:
        keys = {"id", "name", "notes", "captured_at", "parts"}
        m.object_keys(preset, keys, keys)
        clean.append({"id": m.uid(preset["id"]), "name": text(preset["name"], "preset name", 40),
                      "notes": text(preset["notes"], "preset notes", 2000, True),
                      "captured_at": timestamp(preset["captured_at"]), "parts": parts(preset["parts"])})
    if len({p["id"] for p in clean}) != len(clean) or len({p["name"].casefold() for p in clean}) != len(clean):
        m.fail("Gameplay preset IDs and names must be unique")
    return {"id": m.uid(value["id"]), "origin_profile_id": m.uid(value["origin_profile_id"]),
            "revision": m.integer(value["revision"], "gameplay revision", 1, 2147483646),
            "name": text(value["name"], "record name", 40), "notes": text(value["notes"], "record notes", 2000, True),
            "model": model_key(value["model"]), "state": value["state"], "favorite": value["favorite"],
            "captured_at": timestamp(value["captured_at"]), "updated_at": timestamp(value["updated_at"]),
            "parts": parts(value["parts"]), "presets": clean}


def exchange(value):
    keys = {"format", "version", "profile_id", "exported_at", "records"}
    m.object_keys(value, keys, keys)
    if value["format"] != FORMAT or type(value["version"]) is not int or value["version"] != 1:
        m.fail("Unsupported gameplay exchange version")
    if not isinstance(value["records"], list) or len(value["records"]) > MAX_RECORDS:
        m.fail("Gameplay exchange supports at most 128 records")
    rows = [record(row) for row in value["records"]]
    if len({row["id"] for row in rows}) != len(rows): m.fail("Duplicate gameplay record UUID")
    result = {"format": FORMAT, "version": 1, "profile_id": m.uid(value["profile_id"]),
              "exported_at": timestamp(value["exported_at"]), "records": rows}
    if len(m.canonical(result).encode()) > MAX_BYTES: m.fail("Gameplay exchange exceeds 768 KiB")
    return result


def settings(model, part_list, captured_at):
    result = {PREFIX + "sdk_version": "0.16.0", PREFIX + "model_key": model,
              PREFIX + "parts_format": "uint32-hex-v1", PREFIX + "parts_full": "true",
              PREFIX + "captured_at": captured_at, PREFIX + "parts_count": str(len(part_list))}
    for i in range(0, len(part_list), 80):
        result[PREFIX + f"parts.{i // 80 + 1:02}"] = ",".join(part_list[i:i + 80])
    return result


def read_settings(value):
    required = {PREFIX + key for key in ("sdk_version", "model_key", "parts_format", "parts_full", "captured_at", "parts_count")}
    chunks = {PREFIX + f"parts.{i:02}" for i in range(1, 8)}
    actual = {key for key in value if key.startswith(PREFIX)}
    if not required <= actual or actual - required - chunks:
        m.fail("Missing or unknown captured ViceHook fields; arbitrary text is not a game loadout")
    if value[PREFIX + "sdk_version"] != "0.16.0" or value[PREFIX + "parts_format"] != "uint32-hex-v1" or value[PREFIX + "parts_full"] != "true":
        m.fail("Only complete captured ViceHook 0.16.0 part definitions can be exported")
    count = value[PREFIX + "parts_count"]
    if not isinstance(count, str) or not re.fullmatch(r"0|[1-9]\d{0,2}", count) or int(count) > MAX_PARTS:
        m.fail("Invalid captured part count")
    count = int(count)
    wanted = {PREFIX + f"parts.{i:02}" for i in range(1, (count + 79) // 80 + 1)}
    if actual & chunks != wanted: m.fail("Missing or extra captured part chunks")
    result = []
    for key in sorted(wanted):
        chunk = value[key].split(",")
        expected = min(80, count - len(result))
        if len(chunk) != expected: m.fail("Wrong captured part chunk length")
        result.extend(chunk)
    if len(result) != count: m.fail("Captured part count differs")
    return model_key(value[PREFIX + "model_key"]), parts(result), timestamp(value[PREFIX + "captured_at"])


def to_collection(raw):
    source = exchange(raw)
    vehicles = []
    for row in source["records"]:
        data = m.data({"name": row["name"], "model": row["model"], "state": row["state"], "favorite": row["favorite"],
                       "notes": row["notes"], "customization": settings(row["model"], row["parts"], row["captured_at"]),
                       "loadouts": [{"id": p["id"], "name": p["name"], "notes": p["notes"],
                                     "settings": settings(row["model"], p["parts"], p["captured_at"])} for p in row["presets"]],
                       "external_refs": [{"namespace": NAMESPACE, "profile": row["origin_profile_id"], "save_slot": SCOPE, "key": row["id"]}]})
        vehicles.append({"id": row["id"], "revision": row["revision"], "created_at": row["captured_at"], "updated_at": row["updated_at"],
                         "origin": {"collection_id": row["origin_profile_id"], "vehicle_id": row["id"], "kind": "import"}, "data": data})
    return m.document({"format": "leonida-garage", "version": 2, "collection_id": source["profile_id"], "exported_at": source["exported_at"],
                       "vehicles": vehicles, "garages": [], "catalog": []})


def from_collection(raw, vehicle_ids=None):
    source = m.document(raw)
    selected = {m.uid(v) for v in vehicle_ids} if vehicle_ids else None
    if selected and selected - {v["id"] for v in source["vehicles"]}: m.fail("Selected vehicle does not exist")
    rows = []
    for vehicle in source["vehicles"]:
        if selected and vehicle["id"] not in selected: continue
        data = vehicle["data"]
        if not any(key.startswith(PREFIX) for key in data["customization"]):
            if selected: m.fail("Selected record has no complete captured gameplay definition")
            continue
        model, part_list, captured_at = read_settings(data["customization"])
        refs = [r for r in data["external_refs"] if r["namespace"] == NAMESPACE]
        if len(refs) != 1 or refs[0]["save_slot"] != SCOPE or refs[0]["key"] != vehicle["id"]:
            m.fail("Gameplay origin reference is missing or ambiguous")
        presets = []
        for p in data["loadouts"]:
            p_model, p_parts, p_at = read_settings(p["settings"])
            if p_model != model: m.fail("Preset and vehicle have different captured model keys")
            presets.append({"id": p["id"], "name": p["name"], "notes": p["notes"], "captured_at": p_at, "parts": p_parts})
        # Sidecar timestamps use seconds. Collector audit timestamps can retain microseconds.
        updated_at = vehicle["updated_at"][:19] + "Z" if vehicle["updated_at"].endswith("Z") else None
        if updated_at is None: m.fail("Gameplay export requires a UTC collector timestamp")
        rows.append({"id": vehicle["id"], "origin_profile_id": m.uid(refs[0]["profile"]), "revision": vehicle["revision"],
                     "name": data["name"], "notes": data["notes"], "model": model, "state": data["state"], "favorite": data["favorite"],
                     "captured_at": captured_at, "updated_at": updated_at, "parts": part_list, "presets": presets})
    exported_at = source["exported_at"][:19] + "Z" if source["exported_at"].endswith("Z") else None
    return exchange({"format": FORMAT, "version": 1, "profile_id": source["collection_id"], "exported_at": exported_at, "records": rows})
