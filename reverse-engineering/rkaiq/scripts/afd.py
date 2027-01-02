#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check SC3336 flicker measurements and the final decision around the ARM peak finder."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile

from differential import BASE, BINARY, HEAP, ROOT, OriginalArm, regs

# Put this directory's statistics.py after the standard library.
if sys.path[0] == str(ROOT / "reverse-engineering/rkaiq/scripts"):
    sys.path.append(sys.path.pop(0))
sys.path.append(str(ROOT / "baremetal/tools"))
from optical_rows import EVIDENCE, series

PIN = "ff4cb39532e145c2317ac426038a2d57c629940a91d0d8812014e12c9a3c4dc9"
BANDS = EVIDENCE / "camera-sc3336-bands.csv.gz"
REPORT = ROOT / "reverse-engineering/rkaiq/afd-equivalence.json"
TARGET = ROOT / "firmware/rkaiq-rs/target"
IMAGE = "alpine@sha256:ee16d92f96db08d9d2d07da48555a27f3a69d8f0759021dbc601195ed0d2b5bd"


def i32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


class Detector(OriginalArm):
    """Run the original Hann-window generator and AfdProc. Trap only imported services."""

    def hook(self, u, pc, size, user):
        name = self.stubs.get(pc)
        if pc == BASE + 0x117ADE:
            self.z = struct.unpack(
                "<%df" % self.h, u.mem_read(u.reg_read(regs.UC_ARM_REG_R0), 4 * self.h)
            )
        if pc == BASE + 0x117F6A:
            # Save both extrema records before their reduced summaries are published.
            sp = u.reg_read(regs.UC_ARM_REG_SP)
            self.peaks = struct.unpack("<iifiif", u.mem_read(sp + 0x58, 24))
            self.fft = struct.unpack("<H", u.mem_read(sp + 0x4C, 2))[0]
        if name is None:
            return
        args = [u.reg_read(getattr(regs, "UC_ARM_REG_R%d" % i)) for i in range(4)]
        a, b, c, d = args
        if name in ("malloc", "calloc", "_Znaj"):
            n = a * (b if name == "calloc" else 1)
            assert 0 <= n <= 131072
            ptr = self.last
            self.last += max(16, (n + 15) & ~15)
            assert self.last < HEAP + 0x100000
            u.mem_write(ptr, bytes(n))
            u.reg_write(regs.UC_ARM_REG_R0, ptr)
        elif name in ("free", "_ZdaPv"):
            pass
        elif name in ("sqrt", "sin", "cos"):
            x = struct.unpack("<d", struct.pack("<Q", u.reg_read(regs.UC_ARM_REG_D0)))[0]
            y = getattr(math, name)(x)
            u.reg_write(regs.UC_ARM_REG_D0, struct.unpack("<Q", struct.pack("<d", y))[0])
        elif name in ("roundf", "floorf", "ceilf", "cosf"):
            x = struct.unpack("<f", struct.pack("<I", u.reg_read(regs.UC_ARM_REG_S0)))[0]
            y = (
                math.copysign(math.floor(abs(x) + 0.5), x)
                if name == "roundf"
                else getattr(math, name[:-1])(x)
            )
            u.reg_write(regs.UC_ARM_REG_S0, i32(y))
        elif name == "__aeabi_idiv":
            assert a < 0x80000000 and 0 < b < 0x80000000
            u.reg_write(regs.UC_ARM_REG_R0, a // b)
        elif name == "qsort":
            assert c == 8 and d == self.symbols["_Z13comp_longlongPKvS0_"]
            # Comparator orders the low 32-bit word descending, stable on ties.
            items = list(struct.iter_unpack("<II", u.mem_read(a, c * b)))
            items.sort(key=lambda p: -p[0])
            u.mem_write(a, b"".join(struct.pack("<II", *p) for p in items))
        else:
            return super().hook(u, pc, size, user)
        u.reg_write(regs.UC_ARM_REG_PC, u.reg_read(regs.UC_ARM_REG_LR))

    def run(self, b1, b2, w, h, stride, dt):
        self.z = self.peaks = None
        self.last = HEAP + 0x30000
        self.h = h
        self.uc.mem_write(HEAP, bytes(0x400))
        self.uc.mem_write(HEAP + 0xC, struct.pack("<HHII", w, h, stride, stride))
        self.uc.mem_write(HEAP + 0x24, struct.pack("<f", dt))
        for j, b in enumerate([b1, b2]):
            assert len(b) == w * h
            self.uc.mem_write(HEAP + (j + 1) * 0x10000, b)
        assert self.invoke("_Z13CreateHannWinP12AfdContext_si", [HEAP, h]) == 0
        r = self.invoke("AfdProc", [HEAP, HEAP + 0x10000, HEAP + 0x20000], instructions=2000000)
        raw = self.uc.mem_read(HEAP + 0x30, 32)
        assert r == 0 and self.peaks is not None and self.z is not None
        flag, np, dp, nv, dv, strong, index, hz = struct.unpack("<B3xififiif", raw)
        a, n, x, b, m, y = self.peaks
        assert (n, x, m, y) == (np, dp, nv, dv)
        case = dict(
            before=list(b1),
            after=list(b2),
            width=w,
            height=h,
            stride=stride,
            line=dt,
            peaks=[n, a if n else 0, x],
            valleys=[m, b if m else 0, y],
            fft=self.fft,
            bin=index,
            strong=strong,
        )
        words = [flag, i32(hz), *[i32(v) for v in self.z]]
        return case, words


def synthetic():
    rng = random.Random(0xAFD3336)
    for h, stride, rate in ((81, 16, 40800), (135, 8, 33750), (64, 16, 48000)):
        for freq in (0, 30, 50, 60, 80, 90, 95, 100, 110, 120, 125, 130, 150, 180, 240):
            for start in (0, 1.25):
                w = 144 if h == 81 and freq in (60, 100, 120) else 16

                def fields(phase):
                    return bytes(
                        round(100 + 24 * math.cos(phase + math.tau * freq * y * stride / rate))
                        for y in range(h)
                        for _ in range(w)
                    )

                yield f"wave:{h}:{freq}", (fields(start), fields(start + 2), w, h, stride, 1 / rate)
        for w in (7, 16, 41, 144):
            yield "texture", (rng.randbytes(w * h), rng.randbytes(w * h), w, h, stride, 1 / rate)
            yield "steady", (bytes([11]) * w * h, bytes([11]) * w * h, w, h, stride, 1 / rate)


def physical():
    # Repeat a single measured band mean across the thumbnail. No synthetic
    # spatial texture and no claim of reconstructing the ISP thumbnail stream.
    for (gray, lines, _), axis, times, values in series(BANDS):
        assert axis == 0

        def thumb(i):
            return bytes(min(255, round(v / 1024)) for v in values[i] for _ in range(144))

        for gap in (1, 7):
            for index in range(0, 56, 7):
                yield (
                    f"flat:{gray}:{lines}:{gap}",
                    (thumb(index), thumb(index + gap), 144, 81, 16, 1 / 40800),
                )


def replay(command, source, expected):
    result = subprocess.run(command, input=source, text=True, capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr[:500])
    lines = result.stdout.splitlines()
    assert len(lines) == len(expected)
    for i, (line, (name, want)) in enumerate(zip(lines, expected)):
        actual = [int(x, 16) for x in line.split(",")]
        assert len(want) == len(actual)
        for j, (a, b) in enumerate(zip(want, actual)):
            if a != b:
                raise ValueError(f"{name} pair {i} word {j}: vendor {a:08x}, Rust {b:08x}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", action="store_true", help="Verify the ARMv7 Rust build as well")
    ap.add_argument("--write-report", action="store_true", help="Save the validated comparison")
    args = ap.parse_args()
    if args.write_report and not args.arm:
        ap.error("Run both Rust targets before updating the report")
    assert hashlib.sha256(BINARY.read_bytes()).hexdigest() == PIN
    arm = Detector(BINARY)
    source = []
    expected = []
    groups = {}

    def run(cases):
        for name, params in cases:
            case, words = arm.run(*params)
            source.append("afd " + json.dumps(case, separators=(",", ":")) + "\n")
            expected.append((name, words))
            counts = groups.setdefault(name, [0, 0])
            counts[0] += words[0]
            counts[1] += 1
            if len(expected) % 50 == 0:
                print(len(expected), "pairs checked in ARM library", flush=True)

    run(synthetic())
    synthetic_count = len(expected)
    replay([TARGET / "release/numeric-fixture"], "".join(source), expected)
    print("Synthetic comparison passed", synthetic_count, flush=True)
    run(physical())
    data = "".join(source)
    replay([TARGET / "release/numeric-fixture"], data, expected)
    if args.arm:
        path = TARGET / "armv7-unknown-linux-musleabihf/release"
        # Keep the large thumbnail fixture off Docker's duplex attach stream.
        with tempfile.TemporaryDirectory(dir=TARGET) as folder:
            (Path(folder) / "pairs.txt").write_text(data)
            replay(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--platform",
                    "linux/arm/v7",
                    "--network=none",
                    "--mount",
                    f"type=bind,src={path},dst=/bincheck,readonly",
                    "--mount",
                    f"type=bind,src={folder},dst=/input,readonly",
                    IMAGE,
                    "/bin/sh",
                    "-c",
                    "exec /bincheck/numeric-fixture </input/pairs.txt",
                ],
                None,
                expected,
            )
    report = dict(
        binarySha256=PIN,
        bandsSha256=hashlib.sha256(BANDS.read_bytes()).hexdigest(),
        syntheticPairs=synthetic_count,
        panelPairs=len(expected) - synthetic_count,
        filteredRowWords=sum(len(w) - 2 for _, w in expected),
        decisionWords=2 * len(expected),
        mismatches=0,
        armReplayPassed=args.arm,
        scope="Linear equal-exposure thumbnail preprocessing, frequency field and final flag in AfdProc",
        boundaries=[
            "Context and thumbnail geometry supplied. Original peak extraction, window, FFT and candidate ordering feed the Rust decision.",
            "The emulator supplies allocation, memory operations, sorting, integer division and selected host math functions.",
            "The panel inputs are band averages expanded across each row. They contain no horizontal detail.",
        ],
        flagsAndTrials=groups,
    )
    if args.write_report:
        REPORT.write_text(json.dumps(report, indent=2) + "\n")
    elif args.arm:
        assert report == json.loads(REPORT.read_text()), "AFD evidence changed"
    print(
        f"Matched {len(expected)} pairs and {report['filteredRowWords']} filtered rows. ARMv7 Rust replay: {args.arm}"
    )


if __name__ == "__main__":
    main()
