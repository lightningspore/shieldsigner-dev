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

For controller, settings and transaction review changes, the following is a starting sequence. Check the affected modules for additional generators and fixtures.

```sh
mise run baremetal:app:settings:prepare
mise run baremetal:psbt:framing:prepare
for part in app_core controller app_screens seed embit_utils settings_views psbt_review psbt_views
do
  mise exec -- uv run --python 3.13 python "baremetal/tools/prepare_${part}.py" || break
done
git diff --stat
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

## Review record · 2026-12-31

- **Base retained.** Release `SeSi-0.8.7+ShSi-B13` at `efdd1cfd`. The [candidate comparison](https://github.com/3rdIteration/seedsigner/compare/efdd1cfd14e80a076a7e1ae91e9f2270ecbcd44f...3e87710066b7aa65ef4e46965605ede9e7202c00) spans eight first-parent commits, 16 application-tree changes and 14 of 53 guarded inputs. Screen library main matched `33ddc076`.
- **Backport applied.** Home clears pending message data on both paths. When adopting the [0.8.8 merge](https://github.com/3rdIteration/seedsigner/pull/489), remove the shared B13 helper and its calls once upstream supplies the same cleanup. Keep the behavior tests.
- **PSBT migration remains open.** Generate framing before review to refresh shared rejection codes. The screen-default generator encounters a class constant in `render_change_as`. A trial resolving the constant locally allowed generation. Both adapters still read `is_change_addr_verified`. Implement and test all three display states, the address-index warning, per-signer paths and descriptor verification. The approval Back test also needs the new settings dependency.
- **Settings and translations remain open.** Entries rose from 60 to 63. Check `msig_key_paths`, `op_return_burn` and `blind_passphrase`, including stored-settings migration and passphrase visibility. Review the translation gitlink, dependency bounds and SeedKeeper changes. Document any unsupported routes explicitly.
- **B13 validation.** The backport passed 173 bare-metal host tests and 255 Linux adapter tests. The full Pico RAM build passed the startup probe with a pending public message, screensaver recovery and nine desktop comparisons. The interactive app was restarted. No Linux image or development-branch firmware was deployed.
