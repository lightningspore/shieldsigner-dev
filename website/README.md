# ShieldSigner static website

ShieldSigner follows the **SeedPills static-site deployment pattern**: generated HTML,
CSS, JavaScript and downloads served directly by Caddy. Production contains no Python,
Django, Gunicorn, database or application server. The existing shared k3s website chart,
ECR repository and Cloudflare/Traefik route stay in place; routine releases do not change DNS.

## Build and preview

Run the commands below from `website/`. From the repository root, use `website:build`, `website:check` or `website:dev` instead; root `build`/`check`/`dev` are the tscircuit workflows.

The full-size Pico graphics, pinout and prototype kit are checked against `variants/full-size-pico/web-assets.json` and the native PCB. Earlier Mini downloads stay pinned to their published release manifests in `assets/`; the builder verifies their archived native board rather than substituting a newer working board. Asset checksum errors require matching reviewed files and manifests before publishing.

```sh
mise run setup
mise run build
mise run dev        # http://127.0.0.1:8030; rebuild after editing sources
mise run check
VERIFY_SIMULATOR_QR=1 mise run simulator:check  # Standalone, requires Chromium and zbarimg
UI_BASE_URL=http://127.0.0.1:8030 mise run ui:test
UI_BASE_URL=http://127.0.0.1:8030 mise run ui:simulator
UI_BASE_URL=http://127.0.0.1:8030 mise run ui:enclosure
```

Python, Jinja2 and Markdown are **build tools only**. `build` first synchronizes the
explicit public content allowlist, then renders `dist/`. The preview uses Python's
ordinary static-file server; Caddy serves the same document root in production.
Templates live in `templates/`, browser assets in `static/`, and guide/workflow sources
remain in the parent repository's `docs/`. Do not edit generated `content/`, `public/`
or `dist/` copies. All three directories and preview artifacts are ignored by Git.

`version.json` owns the visible development version. The build records the Git revision
and dirty-tree status. Release from a clean committed tree so the footer identifies the
deployed source. `package` checks the generated site, then creates a content-addressed
archive of the static document root and Caddy/container deployment files.

## Pages and interaction

- `/` introduces the full-size Pico with a simulated LCD, the original carrier artwork,
  the rear assembly and a 3D model that loads near the viewport. The screen and the
  test guide share the public text fixture in `docs/pico-test-qr.svg`.
- `/simulator/` runs the [full-size Pico application in WebAssembly](../baremetal/simulator/README.md#browser-simulator).
  Choose an empty target, 12 or 24 public words, a testnet PSBT or a randomly
  selected text sample. The enlarged view also works as a target for a board.
- [Smartcard applets](../docs/SMARTCARD-APPLETS.md) renders at
  `/guides/smartcard-applets/`. Its first four second-level headings supply the
  selector and descriptions. Without scripting the same sections and media links
  remain readable. The two wallet links use `?card=seedkeeper` and
  `?card=satochip` on the simulator. Only the initial boot selects the virtual
  fixture. Restart empties the slot. The site never accesses a physical card.
- `/guides/` features five build guides. Edit the PCB checklist in `docs/workflows.json`
  for `/build/pcb/`. The other steps use `docs/PICO-ASSEMBLY.md`, `docs/PICO-CASE.md`,
  `docs/PICO-TEST.md` and `docs/PICO-MICROSD.md`. Keep the Mini print files clearly identified until a full-size
  kit has been tested. The USB commands live in the appendix at `docs/PICO-FIRMWARE.md`.
  Keep existing article URLs stable.
- `/guides/appendix/` groups supporting articles by topic and links older workflows.
  Register each supporting article in both `GUIDES` and a single `APPENDIX` topic
  in `knowledge/catalog.py`. Search loads the public `/static/guide-search.json`
  on demand.
- `/build/parts/` filters the two carrier variants and calculates quantities locally.
  Its pre-rendered templates preserve exact values, ratings and variant-specific BOMs.
  Query-string bookmarks remain supported with JavaScript.
- `/build/cards/seedkeeper/`, `/build/cards/satochip/` and `/build/cards/diy/` are actual
  static HTML pages. Old `?card=...` bookmarks redirect in the browser.
- `/costs/` covers the earlier Mini and shows a static pie chart of priced first-article items, explicit unquoted costs and quantity examples. It reads the reviewed BOM budget at build time; unknown costs have no chart slice.
- `/downloads/` and `/files/` provide reviewed, checksum-verified hardware sources,
  PDFs, matching fabrication kits and enclosure models.
- `/healthz` is a generated JSON file with hosting mode, version and source revision.
- `/talk/` is the illustrated presentation: reading mode, fullscreen/keyboard
  presentation mode, source links, presenter notes, a multi-vendor multisig example
  and the existing assembly viewer. Its model loads when the section is visible.

The simulator’s static WebAssembly build boots the frozen MicroPython controller,
renders the actual LVGL framebuffer and reads synthetic camera pixels with ZXing.
Only the simulator page loads the worker. It requests no webcam access and has no
persistent wallet storage. Its [virtual cards](../baremetal/simulator/README.md#virtual-cards)
exist only in the current worker. Use test data only. The synthetic transaction can be
signed with the public 12-word seed. See the [rebuild and verification steps](../baremetal/simulator/README.md#rebuild-and-verify)
for firmware updates and outstanding upstream notices.
The website check rejects stale WebAssembly, QR samples and license notices.
Run `mise run baremetal:web:check` from the repository root after changing the firmware.

Edit presentation content in `knowledge/talk.json`, layout in
`templates/knowledge/talk.html`, and behavior/styles in `static/js/talk.js` and
`static/css/talk.css`. All sections are rendered into static HTML. In presentation
mode use arrows/Page Up/Page Down, Home/End, N for notes and Escape for reading
view; form fields and the model canvas retain their own keys. `Present` starts
at the selected section, and URL fragments preserve section links. `Fullscreen`
is optional; normal presentation mode works without that browser API. Print
styles keep sections separate. The bench demo segment is a presenter handoff;
no video or live camera feed is implied by the static case rendering.

Draft 02 has 21 sections, with roughly 21 minutes of speaking cues and room for
interactive exploration in a 25-minute slot. The introduction explains QR signing,
project lineage and the software/hardware boundaries before the build examples.
Expandable block diagrams show interfaces, baseline implementations, replacement
ideas and compatibility checks; the processor/application and OS blocks expand too.
Page 6 explains vendor diversity and the limited authority of an experimental
cosigner rather than reteaching the threshold. The library comparison separates
embit, rust-bitcoin and libwally from their
cryptographic backends. Labels distinguish demonstrated bench changes from design
candidates and integration exercises. KiCad remains the preferred design tool; the
tscircuit translation is a separate AI-assisted case study. Source links and
presenter notes accompany every section. Block details work without JavaScript.

```sh
UI_BASE_URL=http://127.0.0.1:8030 mise run ui:talk
```

Without JavaScript, every guide and task remains readable, card tabs navigate to their
static pages, downloads work, and the complete pill parts list shows quantities for one
board. Filtering, computed multi-board quantities, guide search and WebGL need JavaScript;
the pages explain the fallback. Static model previews remain visible. Alpine retains the
mobile menu and browser-local checklists. Command copy and Three.js are browser-only.
Navigation uses normal document links; HTMX and server-side fragments have been removed.

## Public-file boundary

`scripts/sync-content.py` owns the guide and file allowlist. It verifies board, fabrication,
release and enclosure hashes before publishing. Fresh checkouts fetch missing release assets
from the pinned manifest URLs and verify their checksums. PDFs and STEP models use Git LFS.

Private Telegram/session data, credentials, infrastructure configuration, OS caches and local
cost-analysis outputs are excluded. The container build context accepts only `Dockerfile`,
`Caddyfile` and `dist/`. No repository crawler publishes arbitrary local files.

## Public smartcard media

The three LCD captures come from `baremetal/docs/images/` and the Moon illustration
comes from `baremetal/image-card/moon.png`. Add only reviewed public files to
`scripts/sync-content.py`. Leave CAP packages, console logs and provisioning tools
out of the site.

Ocean is a silent preview of the original [Card Cinema](../baremetal/movie-card/README.md)
animation. The board reads a 24,000-byte sprite file. The browser uses standard video
controls with two encodings of the same 144 frames. To regenerate those previews
from the repository root with FFmpeg installed, run

```sh
mise exec -- uv run --python 3.13 --with pillow==11.3.0 python baremetal/movie-card/animate.py
shasum -a 256 dist/movie-card/ocean.bin
ffmpeg -i dist/movie-card/ocean.gif -an -vf 'scale=320:240:flags=neighbor,fps=12' -c:v libx264 -crf 13 -preset slow -pix_fmt yuv420p -movflags faststart website/static/applets/ocean.mp4
ffmpeg -i dist/movie-card/ocean.gif -an -vf 'scale=320:240:flags=neighbor,fps=12' -c:v libvpx-vp9 -lossless 1 -pix_fmt yuv420p website/static/applets/ocean.webm
```

Check the binary digest against the Ocean entry in
[`smartcard.py`](../baremetal/app/seedsigner_port/smartcard.py) and verify both
previews run for 12 seconds. The normal website build needs no video tools.

## Deploy and rollback

```sh
mise run deploy
```

This delegates to the neighboring `lightningspore-monorepo` helper at
`code/homelab/kubernetes/websites/deploy-shieldsigner.py`. It packages **this repository**,
builds/pushes an immutable linux/amd64 Caddy image, and waits for the existing Helm release.
Cluster credentials and hostnames remain in the private infrastructure repository. The
older electronics website source must not be used to rebuild the current site.

The production pod uses the same small static-service resource profile as SeedPills:
port 8080, non-root UID/GID 1000, read-only root filesystem, writable temporary data/config
volumes, no added capabilities, 16 MiB requested RAM and a 64 MiB limit. Caddy handles
compression, download headers, ordinary 404s and direct file serving.
The image removes Caddy's upstream low-port file capability because this service binds
unprivileged port 8080 and retains the existing drop-all-capabilities policy.

The infrastructure repository records the prior Helm revision/image for rollback. Rolling
back this migration requires restoring the complete previous Helm revision, including its
port/user/environment settings; the former Django image alone cannot use static-service
settings. The intentionally retained VM stack and tunnel have not been changed or stopped.
`deploy:vm` remains an optional explicit-host deployment path for newly packaged static
releases, using `Caddyfile.vm` for its edge proxy. Existing VM release directories retain
their original configuration.

## Verification

`check` tests every generated route, internal link and workflow anchor, canonical metadata,
public-file hashes/private boundaries, both order-kit populations and enclosure artifacts.
Desktop/mobile browser checks exercise BOM filtering/quantities, guide search, card pages,
checklist persistence, command copy, downloads, navigation and no-JavaScript access. The
enclosure suite loads both actual GLBs and exercises controls and static fallbacks.

Website checks do not qualify the physical hardware; the existing first-article limitations
remain part of the documentation.

The PCB ordering checklist links to the homepage section rendered from `knowledge/pcb-faces.html` with large, stacked full-size Pico top/bottom PCB views with PNG and native SVG links. Regenerate the unobstructed 2800 px images with `mise exec -- uv run python scripts/render-board-faces.py --pico-full` from the repository root after a PCB change. This uses a temporary model-free rendering copy and asserts that the native board bytes are unchanged. `scripts/prepare-full-pico-web.py` extracts the 40 native carrier nets and copies reviewed SVG faces. Review regenerated assets and refresh their SHA256 receipts in `web-assets.json` before publishing. `mise run ui:test` checks both images and the full-size link on desktop/mobile.
