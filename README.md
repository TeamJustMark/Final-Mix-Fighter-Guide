# Final Mix Fighter Guide

A browser-based move reference and training guide for **Super Smash Bros. Final Mix** (Ver. 0.01, Ultimate 13.0.5).

Browse the whole roster and the 16 new challengers, review inputs and techniques, inspect frame data, and explore moves with animated character wireframes, skeletons, base hurtboxes and supported hitbox overlays. The page is a minimal risograph print on Final Mix's grey, in its four colours, and works on desktop and phone. Roster portraits are the character select screen art, printed in one ink each, and fade to full colour on hover.

An unofficial, fan-made guide. Not made, endorsed or sold by Nintendo.

## What is in it

- **102 fighters**: the original 86 plus Paper Mario, Conker, Dread Samus, Bandana Dee, Masked Man, Blood Falcon, Tails, Knuckles, Shadow, X, Phoenix Wright, Monster Hunter, Nu-13, Bomberman, Sans and Cuphead, in select-screen order. Search, or filter to the new challengers.
- **What's in Final Mix** pages, taken from the Final Mix instruction booklet: the new challengers, the controls Final Mix adds, a technique quick reference, Training with BEATBREAK, online play (lobby, Battle Arenas, rollback), the launcher, My Music and competitive stages.
- A **Final Mix tip** on each fighter's page.
- For the new fighters: move names and notes where a source describes them (the moveset's own in-game text, its source code where available, and project notes), script-derived frame data and hitbox overlays, and animated previews for all 16.
- Basic controls, advanced techniques and character-specific notes for every fighter, with **FINAL MIX** and **ULTIMATE** badges showing where each move description comes from.

### Where the new-fighter data comes from, and its limits

- **Phoenix Wright, Nu-13, Bomberman:** frame tables and hitbox overlays are read from their move scripts' source (`tools/acmd_frames.py`).
- **The other 13:** read from the compiled plugins by running each move script in a CPU emulator and recording its hitbox calls (`tools/nro_acmd_extract.py`). The method reproduces Nu-13's and Bomberman's source exactly, and agrees with in-game measurements on startup to within one frame.
- Final Mix's per-move balance adjustments are applied, so values are the shipped ones.
- FAF is shown for the 13 only where the script agrees with a measurement; many are blank. Shield advantage is blank for all 16.
- Charge levels, held variants and other branches show the default only. Projectiles and spawned objects are noted but mostly have no hitbox rows.
- Moves no source describes are listed with their input and data only; nothing is invented.
- Previews use each fighter's own hurtboxes, minus any on bones its model lacks. Hair on Peach and Young Link is static.

Peach is documented as she ships in Final Mix (see `tools/data/overrides/peach.json`). Peach, Fox, Falco, Young Link and Sonic are previewed with their modpack models.

## Rebuilding the page

`index.html` is generated. Edit the inputs and run:

```bash
python3 tools/build_finalmix.py
```

| File | Purpose |
| --- | --- |
| `tools/build_finalmix.py` | Builds `index.html` from the pinned base page (`git show 821414d:index.html`) plus the files below |
| `tools/finalmix.css`, `tools/finalmix.js` | Final Mix styling and the added pages |
| `tools/data/booklet.json` | Text from the instruction booklet |
| `tools/data/portraits/`, `tools/extract_css_art.py` | Character select screen art for every fighter (modpack art where a costume replaces the base look) |
| `tools/data/moves/<fighter>.json` | Sourced move notes for the 16 new fighters (each entry records its source) |
| `tools/data/frames/`, `tools/data/collisions/` | Extracted frame tables and hitbox overlays per fighter (overlays are merged into `rig-assets/collisions.js`) |
| `tools/data/overrides/` | Replacement guide data for an existing fighter (Peach) |
| `tools/acmd_frames.py`, `tools/nro_acmd_extract.py` | Extract move data from script source / compiled plugins |
| `tools/data/slot_movedata.json` | In-game measured hit windows, used as a cross-check |
| `tools/prep_finalmix_data.py` | Refreshes `tools/data` and `brand/` from the booklet project |
| `tools/export_rig.py` | Exports a fighter's model and motion clips into `rig-assets/` |
| `brand/` | Four-colour Smash ball (page icon) |

## Run locally

1. Extract the complete guide package.
2. Keep `rig-assets` in the same directory as `index.html`.
3. From that directory, start a local web server:

   ```bash
   python3 -m http.server 8765 --bind 127.0.0.1
   ```

4. Open [the local guide](http://127.0.0.1:8765/index.html).

The prepared build does not require an emulator, game installation, API key, npm install, or compilation to view. Python is only used by the optional local server command above.

Opening the HTML directly may also work, depending on browser restrictions. Use the local server if character assets fail to load.

### Browser requirements

Use a browser that supports WebGL and the `DecompressionStream` API with gzip. Character models and motion clips load as needed from the accompanying asset files. The viewer pauses playback when the page becomes hidden.

## Publish with GitHub Pages

The README describes the project; the interactive guide runs from its HTML file and asset directory.

Prepare the publishing directory as follows:

```text
/
├── index.html                         # Copy of index.html
├── README.md
├── .nojekyll                          # Empty file
└── rig-assets/
    ├── viewer.js
    ├── manifest.js
    ├── collisions.js
    ├── provenance.json
    ├── coverage.json
    ├── (license files)
    └── <fighter>/
        ├── model.js
        ├── index.json
        └── <motion>.js
```

1. Copy `index.html` into the publishing directory as `index.html`, alongside the complete `rig-assets` directory.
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

Expand **Frame data & source notes** to inspect active frames, damage, angles, knockback values, shield values, and source qualifications where available.

## Reading the visualization

### Motion and timing

The viewer plays extracted skeletal animation clips. The timeline displays **animation frames**. Frame tables report **game frames** from the pinned frame-data snapshot.

These values can differ when a move script changes animation speed. Playing a clip at 1× uses its native animation rate; it does not reproduce every motion-rate change or the complete in-game timing sequence.

### Hitboxes

Red collision shapes come from supported literal commands in fighter scripts. The parser handles a limited set of explicit hitbox and grab commands with defined positions, sizes, and lifetimes.

Scripts requiring unsupported branches, loops, dynamic geometry, or runtime behavior do not receive an approximate substitute. The viewer explains when an overlay is unavailable. Script-derived overlays use animation-frame timing.

### Hurtboxes

Green shapes show base hurtbox definitions attached to the character skeleton. They do not reproduce status-specific hurtbox replacements, intangibility, or invulnerability.

### Preview limits

The preview does not simulate movement physics, hitlag, conditional game states, helper-bone constraints, projectiles and other generated objects, opponent models, or partner behavior. Ice Climbers previews show Popo without Nana's partner behavior.

A missing clip is labeled explicitly. An animation with no supported overlay remains useful for inspecting the pose and motion, but should not be interpreted as a complete collision simulation.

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

## Attribution and licenses

The original 86 fighters' move notes, frame tables and scripts in this guide come from the game's own source and frame-data snapshot, its community guide document and SmashWiki (CC BY-SA 4.0). Source-derived material and its dependencies retain their respective licenses; the license files are in `rig-assets`.

The new fighters' movesets, models and animations belong to their authors. Bomberman comes from Ultimate S (AGPL-3.0).

Game models, animations, character names, and artwork retain their respective owners' rights. Their inclusion in an asset export does not assign them the license of the viewer or extraction tools. No blanket license is asserted here for the combined package.
