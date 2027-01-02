# Updating the ShieldSigner application

Start here when the upstream fork publishes a release or changes its development branch. The Linux image uses the fork's Python source with local adapters. The Pico build freezes generated MicroPython modules. A base update needs to account for both.

## Check what moved

From the repository root with the pinned source caches available, run

```sh
git status -sb
mise run upstream:check
mise run upstream:check -- --tag 'SeSi-0.8.7+ShSi-B13'
```

The first check compares [3rdIteration/seedsigner dev](https://github.com/3rdIteration/seedsigner/commits/dev/) and [the screen library main branch](https://github.com/kdmukai/seedsigner-lvgl-screens/commits/main/) with [the lock](../firmware/lvgl-app/sources.lock.json). The second shows how to check a specific application tag. Choose the exact tag from [releases](https://github.com/3rdIteration/seedsigner/releases). A merge from SeedSigner into dev can precede a ShieldSigner release.

The checker requires clean pinned checkouts in `dist/firmware/sources/lvgl`. It fetches missing comparison objects into temporary storage. It reports changed files covered by [source guards](../firmware/lvgl-app/source-guards.json) and a broader runtime diff. Exit zero means the comparison completed. Check the two SHAs to determine whether an update exists. OS, SDK, LVGL itself, translation packs and reference repositories have separate lifecycles.

For a missing checkout, run `mise exec -- uv run python firmware/lvgl-app/sources.py`. This fetches the locked inputs and refuses existing mismatched or dirty caches. Preserve local work before replacing a cache.

## Review the candidate in isolation

Record the current project commit, old and proposed full application SHAs, tag or branch, and the last working image digest. Use a separate worktree with its own ignored build and source directories. Run the following in a shell from the original repository, replacing the sample SHA with the selected candidate.

```sh
candidate=3e87710066b7aa65ef4e46965605ede9e7202c00
old=$(git -C dist/firmware/sources/lvgl/application rev-parse HEAD)
trial=$(mktemp -d)
git worktree add -b "upstream/${candidate:0:12}" "$trial/project" HEAD
cd "$trial/project"
app=dist/firmware/sources/lvgl/application
git clone --no-checkout https://github.com/3rdIteration/seedsigner.git "$app"
git -C "$app" merge-base --is-ancestor "$old" "$candidate"
git -C "$app" log --first-parent --oneline "$old..$candidate"
git -C "$app" diff --stat "$old" "$candidate"
git -C "$app" diff --submodule=short "$old" "$candidate" -- src/seedsigner requirements.txt pyproject.toml .gitmodules
git -C "$app" checkout --detach "$candidate"
```

Investigate a failed ancestry check before proceeding. A shallow clone can lack history. Check dependency changes, submodule URLs and exact gitlinks before initializing needed submodules. Review new imports, screens, settings defaults, error handling, and the behavior on Back or cancellation. Inspect the upstream tests for each changed flow.

## Integrate a reviewed change

1. **Choose the scope.** For a small backport, keep the release pin and add the source commit, local adaptation and removal condition to [upstream divergences](UPSTREAM-DIVERGENCES.md). For a full update, set the application SHA in the lock, `scripts/build-os.sh` and the image manifest in `scripts/prepare-camera-image.py` together. Search for other live consumers with `git grep -n "$old"`. Preserve historical evidence, hardware provenance and previous image identities.
2. **Review each guarded source.** Compare the old and new code before updating its SHA-256. Paths are relative to `src/seedsigner`, including `../main.py`. Keep the guard checks active. Reconcile changes to helpers imported by both the Linux renderer and the MicroPython port. Check [Linux divergences](../firmware/lvgl-app/DIVERGENCES.md) and retire superseded patches.
3. **Prepare the isolated build.** Run the source fetcher after setting the trial lock. Follow [bare-metal setup](../baremetal/README.md) for ignored toolchains and pinned dependency archives. Keep credits and license snapshots. Use the `prepare_*.py` generators for the affected modules. Review both the output and its provenance JSON. Re-run generation and check for unexpected changes. A failed generator may already have written some outputs.
4. **Review UI semantics.** Trace each new view through its screen arguments, the two local adapters, the LVGL builder and return event. Test refusal, warning, cancel and approval independently. If the screen pin changes, check both patch series in `firmware/lvgl-app/patches` and `baremetal/patches/landscape.patch`. Keep the square Mini and landscape Pico profiles working.

Check the application label in [app_version.py](../baremetal/tools/app_version.py) when changing the pin. The fork can retain an old release string after merging a newer SeedSigner base. Unreviewed pins show `dev` with the locked commit. Regenerate both controller and settings views, then run [settings_version_gate.py](../baremetal/micropython/settings_version_gate.py) on the development board to check the splash label, menu selection and Back event.

For controller, settings and transaction review changes, the following is a starting sequence. Check the affected modules for additional generators and fixtures.

```sh
(
set -e
mise run baremetal:app:settings:prepare
mise run baremetal:psbt:framing:prepare
for part in app_core controller app_screens seed embit_models embit_utils settings_views psbt_review psbt_views psbt_review_gate psbt_flow_gate
do
  mise exec -- uv run --python 3.13 --with embit==0.8.0 python "baremetal/tools/prepare_${part}.py"
done
mise run lvgl:app:inventory
git diff --stat
)
```

## Test and roll back

```sh
mise run lvgl:app:test
mise run baremetal:check
mise run baremetal:desktop:check
mise run baremetal:ui:library:build
mise exec -- uv run --python 3.13 python baremetal/tools/build_hello.py --features full-pico-autostart --usb-serial ss-pico-lcd
```

Review changed PNGs before touching the baseline. Load the matching image into RAM on the [dedicated development bench](../baremetal/docs/proxmox-lab.md#full-size-native-application-on-the-stand). Run `mise run baremetal:desktop:hil` using the [simulator guide](../baremetal/simulator/README.md). This interrupts the app. Restore it afterward. Use only public fixtures. The startup and framebuffer tests do not exercise transaction policy. Run the affected PSBT, settings, passphrase, scan and descriptor flows separately. Rebuild and test the Linux image separately before claiming Linux device support.

Record passed and failed checks, skipped coverage, image SHA and target. Commit the reviewed source changes, regenerated files and receipts together. Exclude caches, private bench configuration and sensitive logs. If a candidate fails, keep the previous pin in the main checkout, reload the previous verified RAM image if necessary and preserve the trial diff for follow-up. For a merged regression, revert the integration commits and rebuild from the restored pins.

## Review record 2026-12-31

- **Updated from** release `SeSi-0.8.7+ShSi-B13` at `efdd1cfd`. The [candidate comparison](https://github.com/3rdIteration/seedsigner/compare/efdd1cfd14e80a076a7e1ae91e9f2270ecbcd44f...3e87710066b7aa65ef4e46965605ede9e7202c00) spans eight first-parent commits, 16 application-tree changes and 14 of 53 guarded inputs. Screen library main matched `33ddc076`.
- **New pin** is dev at `3e87710066b7aa65ef4e46965605ede9e7202c00`, including the [0.8.8 merge](https://github.com/3rdIteration/seedsigner/pull/489). B13 remains the latest published ShieldSigner tag at review time. The controller now owns Home cleanup. The translations gitlink moved to `cd2c9fb3588606470e865478c9f91243fe0b6bce`.
- **Host checks** passed all 53 source guards, 173 bare-metal tests, 255 Linux adapter tests, desktop checks and repeat generation. The original parser and port agreed on 60 parsed and 108 rejected public cases.
- **Full-size Pico** ran RAM image `27613e52935986a950d55c9dc5562a3e4d2c2c9c57f4d5e522f552f88fd8894a`. Startup, Home cleanup, screensaver recovery and nine desktop comparisons passed. The settings schema and RAM store tests loaded 63 entries. The new selectors default to Block for unusual multisig paths and OP_RETURN burns, and Auto for hidden passphrases.
- **Public transactions** passed 15 framing cases, numeric SeedQR, 166 review cases and eight signing cases. Two timestamp cases reported the expected unavailable clock. Back left the fixture unsigned. Approval produced a signed QR decoded from the framebuffer.
- **Screen checks** used [upstream_review_gate.py](../baremetal/micropython/upstream_review_gate.py) with the USB console on a fresh development boot. Look for `@@UPSTREAM_REVIEW_PASS`. The gate uses public keys and simulated input/change ownership outcomes to check descriptor routing, exercises passphrase and key-path policy, and renders the safety menu and three pickers. The six desktop frames below matched the Pico framebuffer hashes. These are test inputs with placeholder titles.

![Hidden passphrase, three change states, transaction math and binary OP_RETURN](../baremetal/docs/images/upstream-review-3e877100.png)

For repeat runs, use the same bench transport for `settings_schema_gate.py`, `psbt_framing_gate.py`, `psbt_review_gate.py` (allow 160 seconds), `psbt_flow_gate.py`, `upstream_review_gate.py` and finally `settings_store_gate.py`. The store test changes RAM settings. Reload the clean autostart image afterward.

### Follow-up build for Settings → Version

Commit [577f565](https://github.com/lightningspore/shieldsigner-dev/commit/577f565e210badf1ddc67a968d8e72590e78bce3) uses `0.8.8-dev+3e877100` on the splash screen. Settings shows the same base version and application hash, plus the application commit time in UTC. The fork still labeled its controller B13 at this pin.

The full-size Pico ran RAM image `dd1997218fbe46ff57131225d3685f562e1c1b6672d3779f556f9ab582168240`. All 174 bare-metal host tests passed. On the Pico, startup, screensaver recovery and nine desktop comparisons passed. The [Version test](../baremetal/micropython/settings_version_gate.py) selected the menu entry, matched the desktop framebuffer and returned to Settings with Back. The app was restarted. The transaction results above belong to the earlier image.

**Remaining work** includes persistent settings migration, Linux image and locale builds, Linux device tests and physical SeedKeeper secret operations. That RAM build had smart-card interfaces disabled. These checks cover public fixtures only.

The full-size Pico gained [read-only Smartcard Tools](../baremetal/docs/app/smartcard.md) on 2027-01-02. When pulling upstream changes, preserve the conditional reader entry in Tools and run `mise run baremetal:smartcard:check` and `mise run baremetal:smartcard:sim`. The browser uses its own virtual reader. Test all four names together on the public Ocean/Moon card when possible. A successful first SELECT must leave other applets accessible. Compare protocol and applet versions independently. The jCardSim versions differ from the installed CAPs.
