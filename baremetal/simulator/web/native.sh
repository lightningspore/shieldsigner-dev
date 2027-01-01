#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -eu
cd "$(dirname "$0")/../.."
out="$PWD/build/web"
build() {
    local name="$1" src="$2" pin="$3"
    shift 3
    test "$(git -C "$src" rev-parse HEAD)" = "$pin"
    test -z "$(git -C "$src" status --porcelain --untracked-files=no)"
    emcmake cmake -S "$src" -B "$out/$name" -DBUILD_SHARED_LIBS=OFF \
        -DCMAKE_CXX_FLAGS="-fexceptions" -DCMAKE_BUILD_TYPE=MinSizeRel "$@"
    cmake --build "$out/$name" -j4
}
build qr ../.tools/zxing-cpp-3.1.1/core 287c85df6f961c8efbfb5ffd736cd9457b8b890e \
    -DZXING_READERS=ON -DZXING_WRITERS=OFF -DZXING_ENABLE_1D=OFF \
    -DZXING_ENABLE_AZTEC=OFF -DZXING_ENABLE_DATAMATRIX=OFF -DZXING_ENABLE_MAXICODE=OFF -DZXING_ENABLE_PDF417=OFF
em++ -Oz -fexceptions -std=c++20 -I../.tools/zxing-cpp-3.1.1/core/src -I"$out/qr" -c qr/bridge.cpp -o "$out/qr/bridge.o"
build secp .tools/secp256k1 a660a4976efe880bae7982ee410b9e0dc59ac983 \
    -DSECP256K1_ASM=OFF -DSECP256K1_USE_EXTERNAL_DEFAULT_CALLBACKS=ON \
    -DSECP256K1_BUILD_BENCHMARK=OFF -DSECP256K1_BUILD_TESTS=OFF -DSECP256K1_BUILD_EXHAUSTIVE_TESTS=OFF \
    -DSECP256K1_BUILD_CTIME_TESTS=OFF -DSECP256K1_BUILD_EXAMPLES=OFF -DSECP256K1_ENABLE_MODULE_RECOVERY=ON \
    -DSECP256K1_ENABLE_MODULE_ELLSWIFT=OFF -DSECP256K1_ECMULT_WINDOW_SIZE=8 -DSECP256K1_ECMULT_GEN_KB=2
build regex .tools/pcre2 b2bd4254b379b9d7dc9a3dda060a7e27009ccdff \
    -DPCRE2_BUILD_PCRE2GREP=OFF -DPCRE2_BUILD_TESTS=OFF -DPCRE2_SUPPORT_JIT=OFF -DPCRE2_SUPPORT_UNICODE=ON
