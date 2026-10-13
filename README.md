# HDR Fighter Guide

A browser-based move reference and training guide for **HewDraw Remix v0.50.7 prerelease**, built around **Super Smash Bros. Ultimate 13.0.5**.

Browse fighters, review inputs and techniques, inspect frame data, and explore moves with animated character wireframes, skeletons, base hurtboxes, and supported hitbox overlays. The interface supports desktop and mobile layouts.

This release is a versioned snapshot. It does not automatically track newer HDR builds.

## Features

- Searchable character selection with labeled portraits.
- Basic controls, move inputs, advanced techniques, and character-specific notes.
- **HEWDRAW REMIX** and **ULTIMATE** badges identifying the source of move descriptions.
- Updated v0.50.7 release notes, fighter attributes, and frame tables.
- Original skinned character models and skeletal motion clips, including available HDR replacements.
- Interactive camera rotation and zoom.
- Frame stepping, timeline scrubbing, looping, and playback at quarter, half, or normal speed.
- Separate controls for wireframes, skeletons, base hurtboxes, and supported script hitboxes.
- An exportable JSON database with source metadata and coverage information.

## Included coverage

| Content | Coverage |
| --- | ---: |
| Characters in the guide | 86 |
| Guide move entries | 2,943 |
| Fighters in the frame-data database | 89 |
| Exported character models | 86 |
| Exported motion clips | 9,362 |
| Guide entries with at least one matched clip | 2,768 |
| Guide entries without a matched clip | 175 |
| Supported collision-script records | 1,542 |

The frame-data database includes Mii Brawler, Mii Swordfighter, and Mii Gunner. The guide's existing character roster and exported model library contain the other 86 characters.

Motion clips, guide entries, and collision scripts are separate counts. A guide entry may have several motion variants, and an available animation does not guarantee a supported hitbox overlay. Some generic guide entries do not correspond to a move that the selected fighter possesses.

## Run locally

1. Extract the complete guide package.
2. Keep `rig-assets` in the same directory as `hdr-fighter-guide.html`.
3. From that directory, start a local web server:

   ```bash
   python3 -m http.server 8765 --bind 127.0.0.1
   ```

4. Open [the local guide](http://127.0.0.1:8765/hdr-fighter-guide.html).

The prepared build does not require an emulator, game installation, API key, npm install, or compilation to view. Python is only used by the optional local server command above.

Opening the HTML directly may also work, depending on browser restrictions. Use the local server if character assets fail to load.

### Browser requirements

Use a browser that supports WebGL and the `DecompressionStream` API with gzip. Character models and motion clips load as needed from the accompanying asset files. The viewer pauses playback when the page becomes hidden.

## Publish with GitHub Pages

The README describes the project; the interactive guide runs from its HTML file and asset directory.

Prepare the publishing directory as follows:

```text
/
├── index.html                         # Copy of hdr-fighter-guide.html
├── README.md
├── .nojekyll                          # Empty file
├── hdr-v0.50.7-database.json           # Optional downloadable database
└── rig-assets/
    ├── viewer.js
    ├── manifest.js
    ├── collisions.js
    ├── provenance.json
    ├── coverage.json
    ├── THREE-LICENSE.txt
    ├── HDR-LICENSE.txt
    └── <fighter>/
        ├── model.js
        ├── index.json
        └── <motion>.js
```

1. Copy `hdr-fighter-guide.html` into the publishing directory as `index.html`, alongside the complete `rig-assets` directory.
2. Add this README and an empty `.nojekyll` file. Keep the extracted runtime files together; the ZIP archive itself is not the website.
3. Commit and push the publishing directory to your repository.
4. Open **Settings → Pages**.
5. Under **Build and deployment**, choose **Deploy from a branch**.
6. Select your branch and its publishing folder, such as `main` and `/(root)`, then save.
7. Open the published URL shown in Pages settings after deployment finishes.

The relative asset paths also work when the site is served beneath a repository URL. If publishing from `/docs`, place `index.html` and `rig-assets` together inside `/docs`.

These steps follow GitHub's documentation for [creating a Pages site](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site) and [configuring its publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).

## Using the guide

Choose a fighter, open **Basic Controls**, and select a move category. Select an individual move to see its input, description, source badge, and available preview. Advanced and character-specific techniques are available from the fighter's training menu.

| Viewer control | Action |
| --- | --- |
| Motion / variant | Choose an available motion variant |
| Play / Pause | Start or stop playback |
| −1 / +1 | Step backward or forward by one animation frame |
| Timeline | Scrub to a selected animation frame |
| Restart | Return to the first animation frame |
| Speed | Select ¼×, ½×, or 1× playback |
| Loop | Repeat the clip |
| Drag | Rotate the camera |
| Scroll / pinch | Zoom the camera |
| Reset view | Restore the starting camera view |
| Wireframe | Show or hide the character mesh |
| Skeleton | Show or hide the bone structure |
| Base hurtboxes | Show or hide the base hurtbox definitions |
| Script hitboxes | Show or hide supported source-script collision geometry |

Expand **v0.50.7 frame data & source notes** to inspect active frames, damage, angles, knockback values, shield values, and source qualifications where available.

## Reading the visualization

### Motion and timing

The viewer plays extracted skeletal animation clips. The timeline displays **animation frames**. Frame tables report **game frames** from the pinned HDR frame-data snapshot.

These values can differ when a move script changes animation speed. Playing a clip at 1× uses its native animation rate; it does not reproduce every motion-rate change or the complete in-game timing sequence.

### Hitboxes

Red collision shapes come from supported literal commands in HDR fighter scripts. The parser handles a limited set of explicit hitbox and grab commands with defined positions, sizes, and lifetimes.

Scripts requiring unsupported branches, loops, dynamic geometry, or runtime behavior do not receive an approximate substitute. The viewer explains when an overlay is unavailable. Script-derived overlays use animation-frame timing.

### Hurtboxes

Green shapes show base hurtbox definitions attached to the character skeleton. They do not reproduce status-specific hurtbox replacements, intangibility, or invulnerability.

### Preview limits

The preview does not simulate movement physics, hitlag, conditional game states, helper-bone constraints, projectiles and other generated objects, opponent models, or partner behavior. Ice Climbers previews show Popo without Nana's partner behavior.

A missing clip is labeled explicitly. An animation with no supported overlay remains useful for inspecting the pose and motion, but should not be interpreted as a complete collision simulation.

## Data sources and versioning

This build combines the original guide content with the v0.50.7 release update and pinned frame-data sources:

| Source | Use |
| --- | --- |
| [Official v0.50.7 release notes](https://github.com/HDR-Development/HewDraw-Remix/wiki/v0.50.7%E2%80%90pre%E2%80%90release) | Fighter, system, and stage changes |
| [Pinned HDR source](https://github.com/HDR-Development/HewDraw-Remix/tree/4c1bdf29876263d6e3426b071986e45591e3db7d) | Move scripts and version-specific behavior |
| [Pinned frame-data snapshot](https://github.com/HDR-Development/HDR-Frame-Data-Site/tree/12c97f2f5700cd900ddea135b1e8254713aa1ac7/prerelease) | Frame tables, attributes, and source qualifications |
| [HDR guide document](https://docs.google.com/document/d/1dv7XGIRGmmYVPWyREW39VAehTUFeXqRGn2Zch5O-Fyw/edit) | Original move descriptions and technique notes |
| [SmashWiki](https://www.ssbwiki.com/Super_Smash_Bros._Ultimate) | Ultimate descriptions for entries not covered by the original document |
| [ssbu-recomp](https://github.com/Denkishi/ssbu-recomp) | Extraction tooling used in preparing the local assets |

**HDR source commit:** `4c1bdf29876263d6e3426b071986e45591e3db7d`  
**Frame-data commit:** `12c97f2f5700cd900ddea135b1e8254713aa1ac7`

Models and motions were prepared from Ultimate 13.0.5 assets, with available replacements from the official HDR v0.50.7 package. Individual motion records identify their source. Emulator key files are not included in the prepared output.

The source badge beside a move describes its text source. The viewer separately identifies the motion source, while the adjacent frame table uses the pinned HDR snapshot.

### Recorded source discrepancy

Bowser's back-throw release is recorded as **game frame 23**. The release notes list frame 22, while the v0.50.7 script and rate-adjusted frame table support frame 23. The script releases at animation frame 19 after a motion-rate segment adds four game frames.

This discrepancy is preserved in the database metadata and `rig-assets/provenance.json`.

## JSON database

`hdr-v0.50.7-database.json` includes:

| Field | Contents |
| --- | --- |
| `metadata` | Build versions, source commits, coverage, limitations, and discrepancies |
| `frameData` | Motion records and frame tables for 89 fighters |
| `attributesAndQualifications` | Fighter parameters and source notes |
| `releaseChanges` | Structured fighter changes |
| `officialReleaseNotes` | The official release-note text |
| `guide` | Character-specific guide content |
| `sharedMoves` | Shared move definitions |
| `roster` | The guide's character list |
| `motionManifest` | Available clips, aliases, source paths, and frame counts |
| `collisions` | Supported collision definitions and unsupported-script reasons |
| `unmatchedGuideEntries` | Guide entries without matched motion clips |

The JSON stores metadata and structured move information. Character meshes and motion-track payloads remain in the separate `rig-assets` files.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| The guide opens but models fail to load | Keep `rig-assets` beside the HTML and verify its files were copied completely. |
| A model works locally but not on Pages | Check deployed paths and filename capitalization. Preserve relative paths. |
| The browser reports a WebGL or decompression error | Confirm browser support and that graphics acceleration is available. |
| A move has no animation | Read its unmatched-clip message and check `coverage.json`. |
| Script hitboxes are disabled | The selected script is unsupported or has no available fighter hitbox overlay. |
| A clip's frame number differs from the table | Compare animation frames with game frames and read the source qualifications. |
| Pages shows documentation instead of the app | Ensure `index.html` is at the top of the selected publishing directory. |
| An updated deployment still looks old | Reload the page after the Pages deployment completes; inspect the deployment status if needed. |

## Validation

The prepared build passed checks for all exported model meshes, bone matrices, motion-track values, motion-file mappings, and supported collision intervals. Version-specific frame-data checks, roster search checks, desktop and phone-width browser checks, and package-integrity checks also passed.

These checks validate the exported data and viewer behavior. They do not establish frame-perfect equivalence with the running game.

## Attribution and licenses

HewDraw Remix, its source-derived material, and its dependencies retain their respective licenses. The package includes `HDR-LICENSE.txt` and `THREE-LICENSE.txt` in `rig-assets`.

Game models, animations, character names, and artwork retain their respective owners' rights. Their inclusion in an asset export does not assign them the license of the viewer or extraction tools. No blanket license is asserted here for the combined package.
