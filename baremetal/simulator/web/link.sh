#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -eu
cd "$(dirname "$0")/../../build/web"
em++ -Os -fexceptions -sASYNCIFY -sASYNCIFY_STACK_SIZE=262144 \
    -sSUPPORT_LONGJMP=emscripten -sSTACK_SIZE=1048576 -sINITIAL_MEMORY=50331648 \
    -sENVIRONMENT=worker -sFILESYSTEM=0 -sMODULARIZE -sEXPORT_NAME=ShieldSigner \
    -Wl,--wrap=bm_nativeui_render \
    mp/libmicropython.a ui/libsignerui.a qr/bridge.o qr/libZXing.a \
    regex/libpcre2-8.a secp/lib/libsecp256k1.a wasm32-unknown-emscripten/release/libsimulator.a \
    -o signer.js
