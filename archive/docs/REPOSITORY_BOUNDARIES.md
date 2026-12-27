# Repository boundaries — Silver Palace

These repository roles are authoritative. Do not mix their contents or workflows.

## `skirkzhdimenya-source/neznay` — game data and game research

Use this repository for materials about the Silver Palace game itself:
- extracted game data, tables, assets, schemas, and localization/configuration resources;
- research and audits of in-game content and systems, including chests, mailboxes, collectibles, map objects, world placements, and their game-side identifiers;
- reports derived from those game files.

Read existing game data and reports directly from this repository when GitHub access is available. Do not make the user run local commands merely to retrieve files that can be read from GitHub.

## `skirkzhdimenya-source/SpMap` — BigMap dylib only

Use this repository exclusively for the BigMap dylib project:
- dylib source code and source snapshots;
- dylib development and build-related artifacts;
- runtime logs produced while testing the dylib;
- reports about dylib behavior, compatibility, stability, and runtime testing.

## Hard separation rules

1. Never move or duplicate game-data files, extracted game tables/assets, or game-content research from `neznay` into `SpMap`.
2. Never use `SpMap` as a general repository for Silver Palace game research. It is for the BigMap dylib only.
3. Save every new artifact in the repository matching its purpose: game data/research in `neznay`; BigMap dylib source, runtime evidence, and dylib-specific reports in `SpMap`.
4. Before proposing a repository operation, identify whether the artifact concerns the game itself or the dylib. Do not infer the destination from the fact that both belong to the Silver Palace project.
5. Existing files in `neznay` are the source for game-data investigations. Inspect them directly through GitHub when possible; do not ask the user to locate or export files unnecessarily.

These rules apply across future Silver Palace conversations and override any earlier mistaken description of the repositories.
