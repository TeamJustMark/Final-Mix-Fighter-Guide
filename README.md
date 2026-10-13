Here’s the README as a complete HTML page you can copy and paste. This documents the app; the interactive guide still requires its `rig-assets` folder.

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description"
        content="Documentation for the HDR Fighter Guide: setup, controls, frame data, animation previews, and GitHub Pages deployment.">
  <title>HDR Fighter Guide — README</title>

  <style>
    :root {
      color-scheme: light;
      --background: #f1ebdc;
      --surface: #faf6ed;
      --ink: #302a3b;
      --muted: #655d67;
      --accent: #9b405b;
      --line: #d7cfbf;
      --code-background: #292535;
      --code-ink: #f5eedf;
    }

    * {
      box-sizing: border-box;
    }

    html {
      scroll-behavior: smooth;
      scroll-padding-top: 24px;
    }

    body {
      margin: 0;
      background: var(--background);
      color: var(--ink);
      font-family: system-ui, -apple-system, BlinkMacSystemFont,
                   "Segoe UI", sans-serif;
      line-height: 1.7;
      overflow-wrap: anywhere;
    }

    main {
      width: min(100% - 40px, 1040px);
      margin: 0 auto;
      padding: 56px 0 72px;
    }

    header {
      padding-bottom: 28px;
      border-bottom: 2px solid var(--accent);
    }

    h1, h2, h3 {
      line-height: 1.25;
    }

    h1 {
      margin: 12px 0 18px;
      font-size: clamp(2rem, 6vw, 3.7rem);
      letter-spacing: -0.04em;
    }

    h2 {
      margin: 0 0 20px;
      color: var(--accent);
      font-size: clamp(1.45rem, 3vw, 1.9rem);
    }

    h3 {
      margin: 28px 0 12px;
      font-size: 1.15rem;
    }

    p {
      margin: 0 0 18px;
    }

    section {
      padding-top: 38px;
    }

    a {
      color: var(--accent);
      text-underline-offset: 3px;
    }

    a:hover {
      text-decoration-thickness: 2px;
    }

    a:focus-visible {
      outline: 3px solid var(--accent);
      outline-offset: 4px;
      border-radius: 2px;
    }

    ul, ol {
      padding-left: 24px;
    }

    li + li {
      margin-top: 8px;
    }

    .eyebrow {
      margin: 0;
      color: var(--accent);
      font-size: 0.8rem;
      font-weight: 800;
      letter-spacing: 0.12em;
      text-transform: uppercase;
    }

    .intro {
      max-width: 76ch;
      font-size: 1.1rem;
    }

    .note {
      padding: 16px 20px;
      border-left: 4px solid var(--accent);
      background: var(--surface);
    }

    nav {
      margin-top: 28px;
      padding: 20px;
      border: 1px solid var(--line);
      border-radius: 10px;
      background: var(--surface);
    }

    nav ul {
      display: flex;
      flex-wrap: wrap;
      gap: 10px 22px;
      margin: 0;
      padding: 0;
      list-style: none;
    }

    nav li + li {
      margin-top: 0;
    }

    nav a {
      font-size: 0.9rem;
      font-weight: 650;
    }

    .table-wrap {
      margin: 20px 0;
      overflow-x: auto;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
    }

    .table-wrap:focus-visible {
      outline: 3px solid var(--accent);
      outline-offset: 3px;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      text-align: left;
      font-size: 0.95rem;
    }

    th, td {
      padding: 12px 16px;
      vertical-align: top;
      border-bottom: 1px solid var(--line);
    }

    th {
      background: #e8dfce;
      font-weight: 750;
    }

    tbody tr:last-child td {
      border-bottom: 0;
    }

    code {
      padding: 0.15em 0.35em;
      border-radius: 4px;
      background: #e5dece;
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.88em;
    }

    pre {
      padding: 20px;
      overflow-x: auto;
      border-radius: 8px;
      background: var(--code-background);
      color: var(--code-ink);
      line-height: 1.55;
    }

    pre code {
      padding: 0;
      background: transparent;
      color: inherit;
      overflow-wrap: normal;
    }

    .muted {
      color: var(--muted);
    }

    @media (max-width: 600px) {
      main {
        width: min(100% - 28px, 1040px);
        padding-top: 30px;
      }

      th, td {
        padding: 10px 12px;
      }

      pre {
        padding: 14px;
      }

      nav ul {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
      }
    }

    @media (prefers-reduced-motion: reduce) {
      html {
        scroll-behavior: auto;
      }
    }

    @media print {
      body {
        background: white;
        color: black;
      }

      main {
        width: 100%;
        padding: 0;
      }

      nav {
        display: none;
      }

      pre {
        white-space: pre-wrap;
        background: #eee;
        color: black;
      }

      .table-wrap {
        overflow: visible;
      }

      h2, h3 {
        break-after: avoid;
      }

      tr {
        break-inside: avoid;
      }
    }
  </style>
</head>

<body>
  <main>
    <header>
      <p class="eyebrow">Project documentation</p>
      <h1>HDR Fighter Guide</h1>

      <p class="intro">
        A browser-based move reference and training guide for
        <strong>HewDraw Remix v0.50.7 prerelease</strong>, built around
        <strong>Super Smash Bros. Ultimate 13.0.5</strong>.
      </p>

      <p>
        Browse fighters, review inputs and techniques, inspect frame data,
        and explore moves with animated character wireframes, skeletons,
        base hurtboxes, and supported hitbox overlays. The interface
        supports desktop and mobile layouts.
      </p>

      <p class="note">
        This release is a versioned snapshot. It does not automatically
        track newer HDR builds.
      </p>
    </header>

    <nav aria-label="Documentation sections">
      <ul>
        <li><a href="#features">Features</a></li>
        <li><a href="#coverage">Coverage</a></li>
        <li><a href="#local-setup">Local setup</a></li>
        <li><a href="#github-pages">GitHub Pages</a></li>
        <li><a href="#controls">Controls</a></li>
        <li><a href="#visualization">Visualization</a></li>
        <li><a href="#sources">Data sources</a></li>
        <li><a href="#database">JSON database</a></li>
        <li><a href="#troubleshooting">Troubleshooting</a></li>
        <li><a href="#validation">Validation</a></li>
        <li><a href="#licenses">Licenses</a></li>
      </ul>
    </nav>

    <section id="features">
      <h2>Features</h2>

      <ul>
        <li>Searchable character selection with labeled portraits.</li>
        <li>
          Basic controls, move inputs, advanced techniques, and
          character-specific notes.
        </li>
        <li>
          <strong>HEWDRAW REMIX</strong> and <strong>ULTIMATE</strong>
          badges identifying the source of move descriptions.
        </li>
        <li>
          Updated v0.50.7 release notes, fighter attributes, and frame tables.
        </li>
        <li>
          Original skinned character models and skeletal motion clips,
          including available HDR replacements.
        </li>
        <li>Interactive camera rotation and zoom.</li>
        <li>
          Frame stepping, timeline scrubbing, looping, and playback at
          quarter, half, or normal speed.
        </li>
        <li>
          Separate controls for wireframes, skeletons, base hurtboxes,
          and supported script hitboxes.
        </li>
        <li>
          An exportable JSON database with source metadata and
          coverage information.
        </li>
      </ul>
    </section>

    <section id="coverage">
      <h2>Included coverage</h2>

      <div class="table-wrap" role="region"
           aria-label="Content coverage" tabindex="0">
        <table>
          <thead>
            <tr>
              <th scope="col">Content</th>
              <th scope="col">Coverage</th>
            </tr>
          </thead>
          <tbody>
            <tr><td>Characters in the guide</td><td>86</td></tr>
            <tr><td>Guide move entries</td><td>2,943</td></tr>
            <tr><td>Fighters in the frame-data database</td><td>89</td></tr>
            <tr><td>Exported character models</td><td>86</td></tr>
            <tr><td>Exported motion clips</td><td>9,362</td></tr>
            <tr>
              <td>Guide entries with at least one matched clip</td>
              <td>2,768</td>
            </tr>
            <tr>
              <td>Guide entries without a matched clip</td>
              <td>175</td>
            </tr>
            <tr><td>Supported collision-script records</td><td>1,542</td></tr>
          </tbody>
        </table>
      </div>

      <p>
        The frame-data database includes Mii Brawler, Mii Swordfighter,
        and Mii Gunner. The guide’s existing character roster and exported
        model library contain the other 86 characters.
      </p>

      <p>
        Motion clips, guide entries, and collision scripts are separate
        counts. A guide entry may have several motion variants, and an
        available animation does not guarantee a supported hitbox overlay.
        Some generic guide entries do not correspond to a move that the
        selected fighter possesses.
      </p>
    </section>

    <section id="local-setup">
      <h2>Run locally</h2>

      <ol>
        <li>Extract the complete guide package.</li>
        <li>
          Keep <code>rig-assets</code> in the same directory as
          <code>hdr-fighter-guide.html</code>.
        </li>
        <li>From that directory, start a local web server:</li>
      </ol>

      <pre><code>python3 -m http.server 8765 --bind 127.0.0.1</code></pre>

      <p>
        Open
        <a href="http://127.0.0.1:8765/hdr-fighter-guide.html">
          http://127.0.0.1:8765/hdr-fighter-guide.html
        </a>.
      </p>

      <p>
        The prepared build does not require an emulator, game installation,
        API key, npm install, or compilation to view. Python is only used
        by the optional local server command above.
      </p>

      <p>
        Opening the HTML directly may also work, depending on browser
        restrictions. Use the local server if character assets fail to load.
      </p>

      <h3>Browser requirements</h3>

      <p>
        Use a browser that supports WebGL and the
        <code>DecompressionStream</code> API with gzip. Character models
        and motion clips load as needed from the accompanying asset files.
        The viewer pauses playback when the page becomes hidden.
      </p>
    </section>

    <section id="github-pages">
      <h2>Publish with GitHub Pages</h2>

      <p>
        This documentation describes the project. The interactive guide
        runs from its HTML file and asset directory.
      </p>

      <p>Prepare the publishing directory as follows:</p>

      <pre><code>/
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
    └── &lt;fighter&gt;/
        ├── model.js
        ├── index.json
        └── &lt;motion&gt;.js</code></pre>

      <ol>
        <li>
          Copy <code>hdr-fighter-guide.html</code> into the publishing
          directory as <code>index.html</code>, alongside the complete
          <code>rig-assets</code> directory.
        </li>
        <li>
          Add the documentation and an empty <code>.nojekyll</code> file.
          Keep the extracted runtime files together; the ZIP archive
          itself is not the website.
        </li>
        <li>
          Commit and push the publishing directory to your repository.
        </li>
        <li>Open <strong>Settings → Pages</strong>.</li>
        <li>
          Under <strong>Build and deployment</strong>, choose
          <strong>Deploy from a branch</strong>.
        </li>
        <li>
          Select your branch and its publishing folder, such as
          <code>main</code> and <code>/(root)</code>, then save.
        </li>
        <li>
          Open the published URL shown in Pages settings after deployment
          finishes.
        </li>
      </ol>

      <p>
        The relative asset paths also work when the site is served beneath
        a repository URL. If publishing from <code>/docs</code>, place
        <code>index.html</code> and <code>rig-assets</code> together
        inside <code>/docs</code>.
      </p>

      <p>
        To include this HTML documentation alongside the app, save it as
        <code>readme.html</code>. Use the guide’s HTML for
        <code>index.html</code> if the interactive app should be the home page.
      </p>

      <p>
        These steps follow GitHub’s documentation for
        <a href="https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site">
          creating a Pages site
        </a>
        and
        <a href="https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site">
          configuring its publishing source
        </a>.
      </p>
    </section>

    <section id="controls">
      <h2>Using the guide</h2>

      <p>
        Choose a fighter, open <strong>Basic Controls</strong>, and select
        a move category. Select an individual move to see its input,
        description, source badge, and available preview. Advanced and
        character-specific techniques are available from the fighter’s
        training menu.
      </p>

      <div class="table-wrap" role="region"
           aria-label="Viewer controls" tabindex="0">
        <table>
          <thead>
            <tr>
              <th scope="col">Viewer control</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Motion / variant</td>
              <td>Choose an available motion variant.</td>
            </tr>
            <tr><td>Play / Pause</td><td>Start or stop playback.</td></tr>
            <tr>
              <td>−1 / +1</td>
              <td>Step backward or forward by one animation frame.</td>
            </tr>
            <tr><td>Timeline</td><td>Scrub to a selected animation frame.</td></tr>
            <tr><td>Restart</td><td>Return to the first animation frame.</td></tr>
            <tr><td>Speed</td><td>Select ¼×, ½×, or 1× playback.</td></tr>
            <tr><td>Loop</td><td>Repeat the clip.</td></tr>
            <tr><td>Drag</td><td>Rotate the camera.</td></tr>
            <tr><td>Scroll / pinch</td><td>Zoom the camera.</td></tr>
            <tr><td>Reset view</td><td>Restore the starting camera view.</td></tr>
            <tr><td>Wireframe</td><td>Show or hide the character mesh.</td></tr>
            <tr><td>Skeleton</td><td>Show or hide the bone structure.</td></tr>
            <tr>
              <td>Base hurtboxes</td>
              <td>Show or hide the base hurtbox definitions.</td>
            </tr>
            <tr>
              <td>Script hitboxes</td>
              <td>Show or hide supported source-script collision geometry.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p>
        Expand <strong>v0.50.7 frame data &amp; source notes</strong> to
        inspect active frames, damage, angles, knockback values, shield
        values, and source qualifications where available.
      </p>
    </section>

    <section id="visualization">
      <h2>Reading the visualization</h2>

      <h3>Motion and timing</h3>

      <p>
        The viewer plays extracted skeletal animation clips. The timeline
        displays <strong>animation frames</strong>. Frame tables report
        <strong>game frames</strong> from the pinned HDR frame-data snapshot.
      </p>

      <p>
        These values can differ when a move script changes animation speed.
        Playing a clip at 1× uses its native animation rate; it does not
        reproduce every motion-rate change or the complete in-game
        timing sequence.
      </p>

      <h3>Hitboxes</h3>

      <p>
        Red collision shapes come from supported literal commands in HDR
        fighter scripts. The parser handles a limited set of explicit
        hitbox and grab commands with defined positions, sizes, and lifetimes.
      </p>

      <p>
        Scripts requiring unsupported branches, loops, dynamic geometry,
        or runtime behavior do not receive an approximate substitute.
        The viewer explains when an overlay is unavailable.
        Script-derived overlays use animation-frame timing.
      </p>

      <h3>Hurtboxes</h3>

      <p>
        Green shapes show base hurtbox definitions attached to the character
        skeleton. They do not reproduce status-specific hurtbox replacements,
        intangibility, or invulnerability.
      </p>

      <h3>Preview limits</h3>

      <p>
        The preview does not simulate movement physics, hitlag, conditional
        game states, helper-bone constraints, projectiles and other generated
        objects, opponent models, or partner behavior. Ice Climbers previews
        show Popo without Nana’s partner behavior.
      </p>

      <p>
        A missing clip is labeled explicitly. An animation with no supported
        overlay remains useful for inspecting the pose and motion, but
        should not be interpreted as a complete collision simulation.
      </p>
    </section>

    <section id="sources">
      <h2>Data sources and versioning</h2>

      <p>
        This build combines the original guide content with the v0.50.7
        release update and pinned frame-data sources.
      </p>

      <div class="table-wrap" role="region"
           aria-label="Data sources" tabindex="0">
        <table>
          <thead>
            <tr>
              <th scope="col">Source</th>
              <th scope="col">Use</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>
                <a href="https://github.com/HDR-Development/HewDraw-Remix/wiki/v0.50.7%E2%80%90pre%E2%80%90release">
                  Official v0.50.7 release notes
                </a>
              </td>
              <td>Fighter, system, and stage changes.</td>
            </tr>
            <tr>
              <td>
                <a href="https://github.com/HDR-Development/HewDraw-Remix/tree/4c1bdf29876263d6e3426b071986e45591e3db7d">
                  Pinned HDR source
                </a>
              </td>
              <td>Move scripts and version-specific behavior.</td>
            </tr>
            <tr>
              <td>
                <a href="https://github.com/HDR-Development/HDR-Frame-Data-Site/tree/12c97f2f5700cd900ddea135b1e8254713aa1ac7/prerelease">
                  Pinned frame-data snapshot
                </a>
              </td>
              <td>Frame tables, attributes, and source qualifications.</td>
            </tr>
            <tr>
              <td>
                <a href="https://docs.google.com/document/d/1dv7XGIRGmmYVPWyREW39VAehTUFeXqRGn2Zch5O-Fyw/edit">
                  HDR guide document
                </a>
              </td>
              <td>Original move descriptions and technique notes.</td>
            </tr>
            <tr>
              <td>
                <a href="https://www.ssbwiki.com/Super_Smash_Bros._Ultimate">
                  SmashWiki
                </a>
              </td>
              <td>
                Ultimate descriptions for entries not covered by the
                original document.
              </td>
            </tr>
            <tr>
              <td>
                <a href="https://github.com/Denkishi/ssbu-recomp">
                  ssbu-recomp
                </a>
              </td>
              <td>Extraction tooling used in preparing the local assets.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p>
        <strong>HDR source commit:</strong><br>
        <code>4c1bdf29876263d6e3426b071986e45591e3db7d</code>
      </p>

      <p>
        <strong>Frame-data commit:</strong><br>
        <code>12c97f2f5700cd900ddea135b1e8254713aa1ac7</code>
      </p>

      <p>
        Models and motions were prepared from Ultimate 13.0.5 assets, with
        available replacements from the official HDR v0.50.7 package.
        Individual motion records identify their source. Emulator key files
        are not included in the prepared output.
      </p>

      <p>
        The source badge beside a move describes its text source.
        The viewer separately identifies the motion source, while the
        adjacent frame table uses the pinned HDR snapshot.
      </p>

      <h3>Recorded source discrepancy</h3>

      <p>
        Bowser’s back-throw release is recorded as
        <strong>game frame 23</strong>. The release notes list frame 22,
        while the v0.50.7 script and rate-adjusted frame table support
        frame 23. The script releases at animation frame 19 after a
        motion-rate segment adds four game frames.
      </p>

      <p>
        This discrepancy is preserved in the database metadata and
        <code>rig-assets/provenance.json</code>.
      </p>
    </section>

    <section id="database">
      <h2>JSON database</h2>

      <p><code>hdr-v0.50.7-database.json</code> includes:</p>

      <div class="table-wrap" role="region"
           aria-label="Database fields" tabindex="0">
        <table>
          <thead>
            <tr>
              <th scope="col">Field</th>
              <th scope="col">Contents</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><code>metadata</code></td>
              <td>
                Build versions, source commits, coverage, limitations,
                and discrepancies.
              </td>
            </tr>
            <tr>
              <td><code>frameData</code></td>
              <td>Motion records and frame tables for 89 fighters.</td>
            </tr>
            <tr>
              <td><code>attributesAndQualifications</code></td>
              <td>Fighter parameters and source notes.</td>
            </tr>
            <tr>
              <td><code>releaseChanges</code></td>
              <td>Structured fighter changes.</td>
            </tr>
            <tr>
              <td><code>officialReleaseNotes</code></td>
              <td>The official release-note text.</td>
            </tr>
            <tr>
              <td><code>guide</code></td>
              <td>Character-specific guide content.</td>
            </tr>
            <tr>
              <td><code>sharedMoves</code></td>
              <td>Shared move definitions.</td>
            </tr>
            <tr>
              <td><code>roster</code></td>
              <td>The guide’s character list.</td>
            </tr>
            <tr>
              <td><code>motionManifest</code></td>
              <td>
                Available clips, aliases, source paths, and frame counts.
              </td>
            </tr>
            <tr>
              <td><code>collisions</code></td>
              <td>
                Supported collision definitions and unsupported-script reasons.
              </td>
            </tr>
            <tr>
              <td><code>unmatchedGuideEntries</code></td>
              <td>Guide entries without matched motion clips.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p>
        The JSON stores metadata and structured move information.
        Character meshes and motion-track payloads remain in the separate
        <code>rig-assets</code> files.
      </p>
    </section>

    <section id="troubleshooting">
      <h2>Troubleshooting</h2>

      <div class="table-wrap" role="region"
           aria-label="Troubleshooting reference" tabindex="0">
        <table>
          <thead>
            <tr>
              <th scope="col">Problem</th>
              <th scope="col">What to check</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>The guide opens but models fail to load.</td>
              <td>
                Keep <code>rig-assets</code> beside the HTML and verify
                its files were copied completely.
              </td>
            </tr>
            <tr>
              <td>A model works locally but not on Pages.</td>
              <td>
                Check deployed paths and filename capitalization.
                Preserve relative paths.
              </td>
            </tr>
            <tr>
              <td>The browser reports a WebGL or decompression error.</td>
              <td>
                Confirm browser support and that graphics acceleration
                is available.
              </td>
            </tr>
            <tr>
              <td>A move has no animation.</td>
              <td>
                Read its unmatched-clip message and check
                <code>coverage.json</code>.
              </td>
            </tr>
            <tr>
              <td>Script hitboxes are disabled.</td>
              <td>
                The selected script is unsupported or has no available
                fighter hitbox overlay.
              </td>
            </tr>
            <tr>
              <td>A clip’s frame number differs from the table.</td>
              <td>
                Compare animation frames with game frames and read the
                source qualifications.
              </td>
            </tr>
            <tr>
              <td>Pages shows documentation instead of the app.</td>
              <td>
                Ensure the guide’s <code>index.html</code> is at the
                top of the selected publishing directory.
              </td>
            </tr>
            <tr>
              <td>An updated deployment still looks old.</td>
              <td>
                Reload after the Pages deployment completes.
                Inspect the deployment status if needed.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section id="validation">
      <h2>Validation</h2>

      <p>
        The prepared build passed checks for all exported model meshes,
        bone matrices, motion-track values, motion-file mappings, and
        supported collision intervals. Version-specific frame-data checks,
        roster search checks, desktop and phone-width browser checks,
        and package-integrity checks also passed.
      </p>

      <p>
        These checks validate the exported data and viewer behavior.
        They do not establish frame-perfect equivalence with the running game.
      </p>
    </section>

    <section id="licenses">
      <h2>Attribution and licenses</h2>

      <p>
        HewDraw Remix, its source-derived material, and its dependencies
        retain their respective licenses. The package includes
        <code>HDR-LICENSE.txt</code> and <code>THREE-LICENSE.txt</code>
        in <code>rig-assets</code>.
      </p>

      <p>
        Game models, animations, character names, and artwork retain their
        respective owners’ rights. Their inclusion in an asset export does
        not assign them the license of the viewer or extraction tools.
        No blanket license is asserted here for the combined package.
      </p>
    </section>
  </main>
</body>
</html>
```
