# Configuration

| Setting | Default | Behavior |
|---|---|---|
| `--data-dir PATH` | `LEONIDA_GARAGE_DATA`, otherwise `~/.local/share/leonida-garage` | Global argument before the subcommand; one collection per directory |
| `LEONIDA_GARAGE_DATA` | Unset | Environment alternative to `--data-dir`; command-line value wins |
| `serve --port N` | 8765 | Bind `127.0.0.1` only; 0 selects an available port |
| Session token | Random per server start | Printed in startup URL; API requests require Bearer authentication |

There are no remote endpoints, automatic updates, analytics, native capabilities or game-path settings. UI preferences are per-session; catalog content is in SQLite. New data directories and files use private permissions where the platform supports them. Existing parent directory permissions and disk protection are controlled by the user/OS.

```sh
python3 -m leonida_garage --help
python3 -m leonida_garage --data-dir /path/to/my-garage status
python3 -m leonida_garage --data-dir /path/to/my-garage serve --port 8766
```

The foundation supports 2,000 records and at most 2 MiB of compact vehicle snapshot data per collection, whichever is reached first. Individual requests/import files are limited to 4 MiB; CLI review-plan reads permit 16 MiB because plans include both versions of conflicts. Exports use compact UTF-8 JSON to stay round-trippable. Each vehicle supports 20 tags, 20 loadouts, 40 fields per settings object, and 10 scoped external references. Notes allow 20,000 characters per vehicle. Validation failures leave the last committed data unchanged.

Duplicate review shows up to five possible-match examples per incoming vehicle to bound preview size. These are advisory examples; all UUID and scoped external-identity checks remain complete. Search the collection to inspect additional lookalikes before choosing to add a distinct car.

Every loadout setting is text. Names/identifiers absent from this ledger's supported schema are rejected; unknown user-supplied model and equipment descriptions remain ordinary text. No text is executed. No automatic conversion to native identifiers exists.
