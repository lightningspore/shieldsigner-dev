#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -e
cd "$(dirname "$0")/../.."
if [[ -f .tools/emsdk/emsdk_env.sh ]]; then
    EMSDK_QUIET=1 source .tools/emsdk/emsdk_env.sh
fi
set -u
emcc --version | head -1 | grep -F '4.0.23'
test "$(git -C .tools/micropython rev-parse HEAD)" = 78ff170de9e32c79db6e64d3e33d2bd60002bdcd
test -z "$(git -C .tools/micropython status --porcelain --untracked-files=no)"
uv run --python 3.13 make -C .tools/micropython/mpy-cross -j4
bash simulator/web/native.sh
uv run --python 3.13 python tools/build_ui.py --web
RUSTFLAGS="--remap-path-prefix=$HOME=/build --remap-path-prefix=$PWD=." \
RUSTC=$(rustup which --toolchain 1.93.1 rustc) rustup run 1.93.1 cargo build \
    --locked --manifest-path simulator/web/Cargo.toml --target-dir build/web \
    --release --target wasm32-unknown-emscripten
uv run --python 3.13 make -C micropython -f ../simulator/web/Makefile -j4 all
bash simulator/web/link.sh
for file in signer.js signer.wasm; do
    if grep -aqF "$HOME/" "build/web/$file"; then echo "Unexpected host path in $file"; exit 1; fi
    install -m 644 "build/web/$file" "../website/static/simulator/$file"
done
uv run --python 3.13 python simulator/web/notices.py
