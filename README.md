![Leonida Garage — your setup, your way back. Original neon coastal garage, vehicle outlines and profile cards.](assets/banner.svg)

![Build: experimental](assets/status-experimental.svg) [![Offline CI checks — open workflow for the latest result](assets/status-ci.svg)](https://github.com/ImPanick/leonida-garage/actions/workflows/ci.yml) [![Game and runner compatibility: unverified; no live testing claimed](assets/status-runtime.svg)](docs/COMPATIBILITY.md) [![Requires ViceHook and ViceMenu 0.16.0, Lua API 2](assets/status-sdk.svg)](docs/INSTALLATION.md#vicehook-gameplay-mod)

## What is it?

Leonida Garage keeps restorable vehicle customization profiles and named loadouts. Experimental ViceHook mod with an optional [offline app](docs/USER_GUIDE.md). [MIT](LICENSE), by ImPanick.

## What does it do?

Keep a pinned original setup, recent restore points and a preferred loadout for each local vehicle record. Review apply/undo across reloads. Unexpected part changes block application until reviewed. Native saved-garage persistence is planned.

## How to use it in the game?

Open **ViceMenu > Lua mods > Leonida Garage**. Enable **Authorized offline use this session**, stop as the driver and **Capture current car**. Set its manual state to **owned**, **Bind to current car**, then **Capture named loadout**.

After shop changes, **Save current restore point** and confirm. Use **Loadouts**, **Preview preferred loadout**, **Restore points** or **Preview undo last change**; review and confirm within 15 seconds. Rebind the intended car after reload. Use ViceMenu's configured navigation controls.

[Controls and recovery](docs/GAMEPLAY.md). Live game/runner compatibility remains unverified.

## How to install it?

**Source install; no public binary release.** Download the [public source ZIP](https://github.com/ImPanick/leonida-garage/archive/refs/heads/main.zip). Copy `gameplay/leonida-garage/` into `scripts/` beside your existing `ViceMenu.asi`.

Relative to the folder containing `ViceMenu.asi`, the exact path is **`scripts/leonida-garage/main.lua`**. Select **ViceMenu > Lua mods > Reload Lua mods**. CI runs checks; it does not publish an installer.

Keep personal JSON files when replacing the six code files. Existing v1 data needs **Review sidecar upgrade**. To uninstall, back up the JSON files and remove the mod folder. [Installation and recovery](docs/INSTALLATION.md).
