# Read-only garage observation contract v1

This read-only garage observation contract accepts **synthetic fixtures only**. `ReadOnlyGarageAdapter` in `leonida_garage/adapters.py` describes `describe()` and `read_snapshot()` methods for a future boundary. No plugin is discovered, dynamically loaded or executed. This interface has no native methods. The separate [current-car gameplay boundary](GAMEPLAY_DEVELOPER.md) does not implement persistent native garage identity/reconciliation. The current CLI/UI accepts bounded JSON snapshots and returns read-only comparisons. Declaring capabilities never enables native support.

```json
{
  "contract": "leonida-garage-observations",
  "version": 1,
  "source_kind": "synthetic",
  "adapter": {
    "id": "example.synthetic",
    "version": "0.1.0",
    "target_build": "synthetic-v1",
    "identity_scheme": "synthetic-stable-v1",
    "capabilities": ["read_vehicles", "stable_vehicle_identity", "profile_identity", "save_slot_identity"],
    "native_support": false
  },
  "context": {
    "mode": "offline",
    "profile": "demo",
    "save_slot": "slot-1",
    "snapshot_id": "1a9ff451-e52a-4b5b-84f0-512909428527",
    "observed_at": "2026-01-01T12:00:00Z"
  },
  "vehicles": [{"key": "original-example-1", "name": "Example Roadster", "model": "Original synthetic model", "ownership": "observed", "settings": {"color": "green"}}]
}
```

All fields shown are required; unknown fields fail. UUIDs are canonical lowercase strings. Timestamps require a timezone. Text/setting limits use the same validator as collection data. Observation `ownership` can be `owned`, `observed` or `unknown` but remains an unverified synthetic claim. The mode must be offline, source_kind synthetic and native_support false. Missing/duplicate identity capabilities, empty scope, duplicate stable keys, online/unknown modes and native declarations are rejected.

Run `python3 -m leonida_garage --data-dir GARAGE adapter-preview --input observations.json`, or use the UI's synthetic preview panel. A row matches only an existing exact external reference `(adapter.id, context.profile, context.save_slot, vehicle.key)`. The result exposes matching local UUIDs and observed field differences. It has no mutation/apply endpoint. Missing rows never delete records or remove ownership. Differences do not overwrite personal notes, loadouts, model names or customization. A snapshot ID and collection generation identify the compared scope; the result is not an executable reconciliation plan.

## Requirements for a future native provider

An exact target build must prove legitimate public API availability and stable vehicle identity across reloads, including deletion/reuse semantics and generation information where native IDs can be reused. Plate text and transient entity handles cannot satisfy that identity contract. A provider must prove exact profile/save-slot identity and ownership semantics and expose unknown/absent values without inventing them. Keep native observations separate from manual catalog claims and preserve source/build/time/snapshot provenance. A changed identity scheme needs a new namespace or explicit reviewed migration; version strings alone cannot silently re-key records.

Read operations must be finite, cancelable and limited to owned resources. Offline mode must be positively established; online/unknown contexts fail closed. Late responses from another profile/slot/session must be discarded. Reconciliation needs a new read snapshot and explicit user review for ambiguous matches or changed catalog generations. Missing vehicles remain historical entries. No supported provider is bundled and no evidence in this contract certifies an API/build.

Any future write interface requires a separately versioned contract, explicit action preview, native owned/protected/mission checks, operation IDs, bounded lifetimes, cancellation and retry reconciliation. It must never edit save files, bypass protections, guess native identifiers or infer successful game actions from local catalog updates. This v1 read contract grants no write capability.

## Explicit read-only conflict review in 0.2

Preview now returns a token bound to the exact synthetic snapshot, collection UUID and generation, plus one decision key per scoped reference. Rows retain `matched`/`unmatched` status and add `review_status`: conflict, unchanged or unmatched. A matched difference permits `keep_local`, `investigate` or `acknowledge_difference`; unchanged rows permit `acknowledge`; unmatched rows permit `leave_unlinked` or `investigate`. Defaults preserve the local record and leave unmatched rows unlinked.

The UI lets the user choose these decisions and download a read-only review report. `adapter-review --input observations.json --plan preview.json --output report.json` provides the same workflow after saving the JSON output of `adapter-preview`. The report records the snapshot, collection generation, selected decisions and observed differences. An altered fixture, stale collection, missing row decision or unsupported action is rejected. No decision links records, changes ownership, applies settings, persists observations in the ledger or accesses a game. Reports remain synthetic/unverified and explicitly state `mutation_available: false` and `native_verified: false`.

This is conflict review, not an executable reconciliation plan. Acknowledging a difference means the user reviewed it; it does not attest that an adapter's claim is true. Future supported native observation providers need the documented capability/runtime gates before any provider is admitted. Native garage writes remain a separate unavailable contract. The independently scoped gameplay implementation retains reviewed current-car part application behind the currently unavailable host-authority gate; it does not grant this observation contract any write capability.
