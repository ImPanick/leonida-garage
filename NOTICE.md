# Notices and license scope

Original Leonida Garage code, tests, documentation and artwork are Copyright (c) 2026 ImPanick and are licensed under [MIT](LICENSE). That license applies only to original project material; it does not relicense any third-party material or grant rights in a game.

## External SDK prerequisite

The authored adapter targets **ViceHook / ViceMenu 0.16.0, Lua API 2**, public source commit [`b0992801087c635fb814ad86db1603e0095e791e`](https://github.com/0x000NULL/vicehook/tree/b0992801087c635fb814ad86db1603e0095e791e). ViceHook's own code is MIT-licensed by its contributors. ViceHook, ViceMenu and their SDK/runtime components are installed independently; none of their binaries, loaders, headers or implementation code are bundled here. Retain the upstream license/notices with that separate installation.

Upstream notices reviewed: [v0.16.0 NOTICE](https://github.com/0x000NULL/vicehook/blob/v0.16.0/NOTICE.md) and [v0.31.0 NOTICE](https://github.com/0x000NULL/vicehook/blob/v0.31.0/NOTICE.md). Version 0.31.0 documentation was evaluated at commit [`d6e64257c222e4eeddc9bcbf4688bb62fdeec48a`](https://github.com/0x000NULL/vicehook/tree/d6e64257c222e4eeddc9bcbf4688bb62fdeec48a); it is not an admitted runtime target.

## NativeDB API-reference attribution — CC BY 4.0

Selected native names and argument mappings referenced by the independently authored adapter were consulted through ViceHook's generated SDK declarations. Credit: **GTA VI NativeDB contributors**, distributed by **ScriptHook VI (`modpapi/scripthook-vi`, commit `505c54a`)**, and **ViceHook contributors (`0x000NULL/vicehook`)** for the generated declarations. Upstream identifies the database as `nativedb/db/1794606036/native_table_full.json`, mirrored as `data/natives-1794606036.json`, under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/) ([legal code](https://creativecommons.org/licenses/by/4.0/legalcode)). Its source repository is reported by upstream as no longer online; the linked upstream notices retain that provenance.

Garage's reference adaptation is a small selection of API identifiers/argument contracts used in original Lua calls and authored test doubles. No NativeDB database, numerical native-ID table, generated wrappers or runtime tables are redistributed. Any applicable CC BY 4.0 rights in that reference information remain under CC BY 4.0, separately from Garage's original MIT code. The adapter's storage, UI, authorization, transactions and restore logic are independently authored.

CC BY 4.0 covers only rights held by those contributors. It grants no rights over Rockstar Games / Take-Two game files, proprietary code, assets or trademarks. Attribution is not a Rockstar license, endorsement or assurance against legal claims.

## Distribution inventory

| Material | License / treatment | Included here |
|---|---|---|
| Original Garage source, tests, docs and SVG artwork | MIT, ImPanick | Yes |
| Selected NativeDB-derived API-reference information | Attribution retained above; CC BY 4.0 where applicable | Only referenced names/argument contracts, not a database or generated code |
| ViceHook / ViceMenu / SDK / NativeDB tables / runtime loaders | Separate upstream licenses and installation | No |
| Python, Lua 5.4.7, Playwright and Chromium | Independently installed runtime/test tools under their own licenses | No runtime/tool binaries or vendored sources |

Keep this file and `LICENSE` with source copies, generated packages and installations. The gameplay package includes both beside `main.lua`; a source-folder installation must copy both root files there. The Python wheel includes both in its license metadata directory. A future original compiled plugin must carry these and any additional applicable notices identified by its reviewed license inventory; third-party code must never be relabeled MIT merely because Garage is MIT.

This is an independent, unofficial project for authorized offline single-player use. Rockstar Games and Take-Two retain their respective rights. No affiliation or endorsement is claimed. The current provenance review found no obvious direct redistribution of Rockstar material; that finding and these safeguards do not establish immunity from legal claims.
