# SPDX-License-Identifier: MIT
"""Compare pinned application and screen inputs without switching the build tree."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from firmware_paths import LVGL_SOURCES, ROOT

CONFIG = ROOT / "firmware/lvgl-app"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def inspect_input(name, spec, ref):
    checkout = LVGL_SOURCES / name
    url, pin = spec["url"], spec["commit"]
    if git(checkout, "rev-parse", "HEAD").decode().strip() != pin or git(
        checkout, "status", "--porcelain"
    ):
        raise SystemExit(f"{name} checkout must be clean at {pin}")
    refs = dict(
        line.split()[::-1]
        for line in git(
            checkout, "ls-remote", url, ref, ref + "^{}", "refs/tags/SeSi-*"
        )
        .decode()
        .splitlines()
    )
    if ref not in refs:
        raise SystemExit(f"No exact upstream ref {ref}")
    target = refs.get(ref + "^{}", refs[ref])
    print(f"{name}  {pin} -> {target}  ({ref})", flush=True)
    if name == "application":
        print(
            "Published SeSi tags:",
            ", ".join(
                sorted(
                    r[10:]
                    for r in refs
                    if r.startswith("refs/tags/") and not r.endswith("^{}")
                )
            ),
        )
    if pin == target:
        return
    # Read the pinned tree through Git alternates. Fetch only into disposable storage.
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        git(repo, "init", "--quiet", "--bare")
        objects = git(
            checkout, "rev-parse", "--path-format=absolute", "--git-path", "objects"
        )
        if subprocess.run(
            ["git", "-C", str(checkout), "cat-file", "-e", target + "^{commit}"],
            stderr=subprocess.DEVNULL,
        ).returncode:
            git(repo, "fetch", "--quiet", "--no-tags", "--depth=1", url, ref)
            if git(repo, "rev-parse", "FETCH_HEAD^{commit}").decode().strip() != target:
                raise SystemExit(
                    f"{ref} changed during fetch. Run the comparison again."
                )
        (repo / "objects/info/alternates").write_bytes(objects)
        print(git(repo, "diff", "--shortstat", pin, target).decode().strip())
        if name != "application":
            return
        guards = json.loads((CONFIG / "source-guards.json").read_text())
        changed = (
            git(repo, "diff", "--name-only", "--no-renames", "-z", pin, target)
            .decode()
            .split("\0")
        )
        touched = []
        for key, expected in guards.items():
            path = (
                (checkout / "src/seedsigner" / key)
                .resolve()
                .relative_to(checkout.resolve())
                .as_posix()
            )
            if (
                hashlib.sha256(git(repo, "show", pin + ":" + path)).hexdigest()
                != expected
            ):
                raise SystemExit("Existing guard mismatch: " + key)
            if path in changed:
                touched.append(key)
        print(f"{len(touched)} of {len(guards)} guarded inputs changed")
        print(*touched, sep="\n")
        print("Review other runtime inputs and submodules too:")
        print(
            git(
                repo,
                "diff",
                "--stat",
                pin,
                target,
                "--",
                "src/seedsigner",
                "requirements.txt",
                "pyproject.toml",
                ".gitmodules",
            ).decode()
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Exact application release tag instead of dev")
    args = parser.parse_args()
    lock = json.loads((CONFIG / "sources.lock.json").read_text())
    inspect_input(
        "application",
        lock["application"],
        "refs/tags/" + args.tag if args.tag else "refs/heads/dev",
    )
    inspect_input("screens", lock["screens"], "refs/heads/main")
