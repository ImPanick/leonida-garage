# Permanent contribution and release guardrails

These rules apply to every public branch tip, inbound contribution and distributable. They preserve Garage's vehicle/loadout/restore vision and modular boundary; a missing supported capability gates the unsafe operation rather than deleting its implementation or portable workflow.

## Provenance and licensing

- Accept original code/art or specifically reviewed compatible material with a source URL, author/rights holder, exact version, license and description of changes. Record approved third-party scope in root `NOTICE.md` before inclusion. Review contribution provenance; CI cannot determine ownership by inspecting bytes alone.
- Do not commit or distribute game files, Rockstar assets, proprietary or leaked code/data, screenshots/fonts taken from a game, game binaries, SDK/runtime loaders, DRM bypasses, anti-cheat circumvention or online-game features. Keep branding/artwork independently authored. Keep the existing repository name and ImPanick copyright; use the authorized GitHub handle/no-reply for project-owner attribution.
- ViceHook/ViceMenu are independently installed prerequisites. Do not vendor their binaries, generated NativeDB tables, headers or implementation. Preserve their separate licenses and applicable NativeDB CC BY 4.0 attribution; those licenses are not grants of Rockstar/Take-Two rights. Do not relicense others' work.
- The approved inventory is in `NOTICE.md`. Carry `LICENSE` and `NOTICE.md` in source, wheel metadata and beside installed gameplay scripts. Review any future compiled distribution for additional required notices.

## Runtime authorization

Before any gameplay-native call, game-state read or effect, require genuine, current host authorization of offline single-player story mode. Online, unknown mode, missing/erroring capability, transition, changed session or changed authorization generation must deny. Recheck immediately before each host read/effect. User consent, a settings/JSON flag, a session number, free-roam flow or a false inferred online native is not proof.

The reviewed 0.16.0 API does not document the needed pre-native authorization signal. The shipped adapter therefore gates current-car operations before querying a native. Its implementation remains intact behind an internal host-authority seam. There is no production bypass setting. Only authored standalone test hosts supply a mock authority, explicitly without claiming SDK/game compatibility. Admitting a real provider requires documented public bindings, provenance/license review, exact-target runtime evidence and negative transition tests.

On loss of authority, stop further gameplay calls and invalidate live reviews/bindings. Do not attempt native rollback/cleanup in an unauthorized context. Garage spawns no cleanup-owned entities; retain the pending journal and local restore evidence. Notebook/import/export, local profile edits and sidecar backup/recovery remain available. Never overwrite native saves or infer durable saved-car identity from plates/models/transient handles/tags.

## Packages and CI

Current outputs are original text/SVG source and gameplay ZIPs and a pure-Python wheel. Build from a clean audited commit. Use deterministic positive member inventories, canonical notice/license copies and explicit install paths. Reject private data, unknown members, unsafe archive paths/symlinks, runtime/game/native binaries, nested archives and forbidden game-data classes, even when renamed as text where identifiable. Test missing/changed notices and contamination regressions against actual ZIP/wheel bytes.

A future project-owned compiled plugin is not automatically a third-party loader. Admit it only by its exact reviewed project name, source/build provenance, reproducible output and license inventory, with dedicated artifact verification. Do not add blanket binary exemptions or classify another project's own plugin by Garage's current text-only output rules.

CI must run shipped-entry denial tests, authored-host positive implementation tests, offline/unknown/transition/lost-capability cases, archive/notice verification, wheel lifecycle and clean source extraction. Print output manifests/hashes for audit. CI setup may obtain pinned development tools, but packages must not contain them. Do not add public release or Actions artifact distribution merely to satisfy a notice audit; source-only installation remains supported.

Inspect all public branch tips and existing releases/artifacts before changing distribution policy. Record older downloadable copies missing new notices; preserve history and do not delete or replace prior public artifacts without authorization. No force pushes or branch merges are implied by this policy.

## Truthful status

Keep README artwork and its four concise sections, with the shared compact legal footer. Clearly distinguish implemented portable/synthetic-host behavior, disabled runtime capabilities and actual authorized game validation. CI success is not game compatibility or a playable-build claim. The absence of obvious redistribution is not immunity from legal claims. Record limitations and exact test/commit evidence in developer documentation and ignored private notes.
