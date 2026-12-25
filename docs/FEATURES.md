# Collector features

| Area | Shipped behavior |
|---|---|
| Vehicle identity | Permanent local UUID, owned/observed/desired state, personal name/model label and optional plate. Plates may repeat. Archiving preserves identity/history. |
| Personal garages | Named garage records, location/notes, numbered slots and capacity. Only manually owned vehicles can reserve slots. Each slot has one vehicle; capacity changes validate every reservation. |
| Model catalog | User-authored manufacturer/model records and variant UUIDs. Renaming a model/variant preserves links. Removing referenced variants or assigning another model's variant is refused. |
| Favorites and tags | Per-vehicle favorites, up to 20 custom tags, exact tag filters and grouped tag counts. Tags compare case-insensitively; original spelling remains stored. |
| Search and filters | Names, personal model labels, manufacturer/model/variant labels, plates, tags and notes; combine state, favorite, archive, garage, catalog and exact tag filters. Sort by name, favorites or recency. |
| Dashboards | All-record state/favorite/archived/loadout counts, unallocated owned vehicles, catalog counts, garage reservations/free slots and linked model inventories. Archived records remain in dashboard totals. |
| Configuration comparison | Compare base customization or a named preset on either vehicle. Preset text settings overlay the base for comparison. Differences identify added, removed and changed values; no setting is applied to a game. |
| History and provenance | Vehicle, garage and catalog before/after snapshots, origin claims, local revisions and import source context. History is application-maintained, not tamper-proof proof of ownership. |
| Change review and undo | Vehicle field diffs bound to collection generation. Reviewed apply checks freshness. Undo restores selected historic data as a new revision, validates links/capacity and creates a backup; retries return the original receipt. |
| Safe transfer | Versioned compact JSON includes vehicles, garages, catalog and variants. Same-ID conflicts default to keep local. Possible duplicates default to skip. All selected dependencies validate together before atomic commit. |
| Recovery | Full SQLite backups retain history and receipts. Doctor checks exact schema, integrity, indexes, references, revision chains and current snapshots. Restore creates a fresh database in an empty folder. |
| Migration | Explicit schema 1 dry-run/apply; validated backup before transactional schema 2 conversion. UUIDs, revisions, history and provenance remain intact. Unknown/corrupt schemas are refused. |
| Read-only reconciliation | Synthetic scoped observation diffs with keep-local/investigate/acknowledge decisions. Download a review report; neither local records nor native saves change. |

Garages/catalog entries can be archived. Existing reservations/links remain valid, while new links to archived entities are refused. Archived vehicles keep their slot reservation; explicitly clear an allocation to release it. Garage names and manufacturer/model pairs are unique case-insensitively, including archived records.

The separate experimental [ViceHook mod](GAMEPLAY.md) retains current-car capture, reviewed part diffs and persistent per-vehicle restore/undo implementation. Those game reads/effects are gated until a legitimate host can authorize offline story mode; only explicitly authored-host fixtures enable them in tests. Existing local profiles, manual edits/preferred choices, definition import/export and sidecar recovery remain usable. The offline browser never controls a game. Player outfits/gear, native garage spawn/store/retrieve, verified native ownership, automatic discovery, account syncing and save-file access are unavailable. Unknown model/equipment descriptions stay user text. The product supplies no game model IDs or game data.
