# Configuration and supported limits

| Setting | Default | Behavior |
|---|---|---|
| `--data-dir PATH` | `LEONIDA_GARAGE_DATA`, otherwise `~/.local/share/leonida-garage` | Global argument before the subcommand; one independent collection per folder |
| `LEONIDA_GARAGE_DATA` | Unset | Environment alternative; explicit command-line value wins |
| `serve --port N` | 8765 | Binds `127.0.0.1` only; 0 selects a free port |
| Session token | Random each server start | Printed in startup URL; required as API Bearer authentication |

```sh
python3 -m leonida_garage --help
python3 -m leonida_garage --data-dir GARAGE status
python3 -m leonida_garage --data-dir GARAGE serve --port 8766
```

There are no remote endpoints, analytics, automatic updates, native capabilities, game-path settings or global input hooks. Data is unencrypted local SQLite; use an appropriate OS account/storage policy. New files/folders get private permissions where supported. Existing parent-folder permissions remain under user control. UI session storage holds only the ephemeral session token; collection records live in the chosen data directory.

Schema/JSON version 2 supports at most **2,000 vehicles, 100 garages and 500 catalog models**, with a combined **3 MiB compact snapshot-data** limit. Each garage has 1–500 numbered slots. A model supports 50 named variants. A vehicle supports 20 tags, 20 loadouts, 40 text fields per settings object, 10 scoped external references and 20,000 note characters. Resource notes allow 10,000 characters. Strings normalize to NFC and trim outer whitespace. Commas delimit tags and cannot occur inside tag names.

Import/request bodies are capped at 4 MiB. CLI review-plan files permit 32 MiB because they include incoming records and diffs. Compact exports remain round-trippable within the input limit. Duplicate review shows at most five advisory match examples per incoming vehicle; UUID and scoped external-identity checks are complete. Search the collection for more lookalikes before adding a distinct car.

The UI displays 40 vehicles per page. The query API permits page sizes 1–100. Garage/model management shows up to 20 matching cards; refine its search to reach additional records. History defaults to 100 events, accepts up to 1,000, and targets a 2 MiB raw-text budget per page while always permitting one complete event. Use the returned last sequence as a `before` cursor for stable older pages. Full history stays in SQLite backups. Long-lived history and backup storage are not automatically pruned.

All settings are text definitions. Unknown schema fields, invalid references, nonfinite JSON numbers, duplicate JSON keys and unsupported versions fail validation. No text is executed or converted to native identifiers.

## Gameplay configuration

The separate Lua mod targets exactly ViceHook/ViceMenu 0.16.0 API 2. All controls live in its ViceMenu page; it registers no hotkeys. **Authorized offline use this session** defaults off on every load and is never persisted. The toggle is consent only; it cannot authorize game reads/effects. Shipped current-car operations are gated because no documented pre-native offline-story host capability was found. The retained apply implementation additionally requires a manual owned claim and fresh binding/review. There is no configuration bypass. Local notebook/import/export and sidecar recovery remain available. Sidecar limits, native guard semantics and recovery files are documented in [gameplay usage](GAMEPLAY.md) and [the boundary contract](GAMEPLAY_DEVELOPER.md). Desktop `LEONIDA_GARAGE_DATA`/`--data-dir` do not change the mod's own-folder file location.
