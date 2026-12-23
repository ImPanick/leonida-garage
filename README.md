## What is it?

Leonida Garage is a vehicle collector and experimental ViceHook loadout mod, with an optional offline collection app. [MIT](LICENSE), by ImPanick.

## What does it do?

Capture your current car, keep named part loadouts and notes, review changes before applying them, and undo the last verified change. The [collector app](docs/USER_GUIDE.md) adds garages, variants, tags, comparisons and backups.

## How to use it in the game?

Open **ViceMenu > Lua mods > Leonida Garage**. Enable **Authorized offline use this session**, stop as the driver, and **Capture current car**. Set its manual state to **owned**, **Bind to current car**, then **Capture named loadout**. Select a saved loadout, review its part changes and confirm within 15 seconds. **Preview undo last change** reviews an undo. Use ViceMenu's configured navigation controls.

Targets ViceHook/ViceMenu **0.16.0**; game runtime validation is pending. [Usage and recovery](docs/GAMEPLAY.md).

## How to install it?

From a clean Git checkout, run `python3 scripts/build_gameplay.py` (Python 3.11+). Extract `dist/leonida-garage-0.3.0-vicehook.zip`; copy its `scripts/leonida-garage` folder into `scripts` beside your existing ViceMenu installation. Select **ViceMenu > Lua mods > Reload Lua mods**. From a source ZIP, copy `gameplay/leonida-garage` to that same destination directly.

For updates or uninstall, first copy your Garage JSON files elsewhere; replace only the six mod code files to update, or remove the mod folder to uninstall. [Full installation and offline app](docs/INSTALLATION.md).
