![Leonida Garage — your setup, your way back. Original neon coastal garage, vehicle outlines and profile cards.](assets/banner.svg)

![Build: experimental](assets/status-experimental.svg) [![Offline CI checks — open workflow for the latest result](assets/status-ci.svg)](https://github.com/ImPanick/leonida-garage/actions/workflows/ci.yml) [![Game and runner compatibility: unverified; no live testing claimed](assets/status-runtime.svg)](docs/COMPATIBILITY.md) [![Requires ViceHook and ViceMenu 0.16.0, Lua API 2](assets/status-sdk.svg)](docs/INSTALLATION.md#vicehook-gameplay-mod)

## What is it?

Leonida Garage keeps restorable vehicle customization profiles and named loadouts. Experimental ViceHook mod with an optional [offline app](docs/USER_GUIDE.md). [MIT](LICENSE), by ImPanick.

## What does it do?

Keep a pinned original setup, recent restore points and a preferred loadout for each local vehicle record. The reviewed apply/undo implementation preserves changes across reloads and rejects unexpected parts. Current-car operations await host-reported offline story-mode authorization; native saved-garage persistence is planned.

## How to use it in the game?

Open **ViceMenu > Lua mods > Leonida Garage** for existing profiles, notes, preferred loadouts, reviewed imports/exports and local sidecar recovery. The [offline app](docs/USER_GUIDE.md) also works without a game.

Current-car capture/apply/undo are gated until a documented host capability can authorize offline single-player story mode. The user toggle alone cannot enable them. [Retained controls and recovery](docs/GAMEPLAY.md).

## How to install it?

**Source install; no public binary release.** Download the [public source ZIP](https://github.com/ImPanick/leonida-garage/archive/refs/heads/main.zip). Copy `gameplay/leonida-garage/` into `scripts/` beside your existing `ViceMenu.asi`, and copy root `LICENSE` and `NOTICE.md` into that mod folder.

Relative to the folder containing `ViceMenu.asi`, the exact path is **`scripts/leonida-garage/main.lua`**. Select **ViceMenu > Lua mods > Reload Lua mods**. CI runs checks; it does not publish an installer.

Keep personal JSON files when replacing the six code files. Existing v1 data needs **Review sidecar upgrade**. To uninstall, back up the JSON files and remove the mod folder. [Installation and recovery](docs/INSTALLATION.md).

> **Legal:** Independently developed, unofficial mod for authorized offline single-player use only. Original project code is [MIT-licensed](LICENSE). ViceHook is a separately installed prerequisite; no game files, proprietary assets, loaders or circumvention tools are distributed. Rockstar Games and Take-Two retain their respective rights; no affiliation or endorsement. See [NOTICE.md](NOTICE.md) for third-party attribution.
