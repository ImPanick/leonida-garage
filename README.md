## What is it?

Leonida Garage keeps restorable vehicle customization profiles and named loadouts. Experimental ViceHook mod with an optional [offline app](docs/USER_GUIDE.md). [MIT](LICENSE), by ImPanick.

## What does it do?

Keep a pinned original setup and recent restore points for each vehicle record. Review loadout changes, remember a preferred setup, and undo across reloads. Changes made outside Garage block application until you review and save the current state.

## How to use it in the game?

Open **ViceMenu > Lua mods > Leonida Garage**. Enable **Authorized offline use this session**, stop as the driver and **Capture current car**. Set its manual state to **owned**, **Bind to current car**, then **Capture named loadout**.

After shop changes, **Save current restore point** and confirm. Use **Loadouts**, **Preview preferred loadout**, **Restore points** or **Preview undo last change**; review and confirm within 15 seconds. Rebind the intended car after reload. Use ViceMenu's configured navigation controls.

Targets ViceHook/ViceMenu **0.16.0**. Game runtime validation is pending; native saved-car identity is not established. [Usage](docs/GAMEPLAY.md).

## How to install it?

From a clean Git checkout, run `python3 scripts/build_gameplay.py` (Python 3.11+). Extract `dist/leonida-garage-0.4.0-vicehook.zip`; copy its `scripts/leonida-garage` folder into `scripts` beside `ViceMenu.asi`, then **Reload Lua mods**. From a source ZIP, copy `gameplay/leonida-garage` into that host's `scripts` folder.

Keep personal JSON files when replacing the six code files. Existing v1 data needs **Review sidecar upgrade**. To uninstall, back up the JSON files and remove the mod folder. [Installation and recovery](docs/INSTALLATION.md).
