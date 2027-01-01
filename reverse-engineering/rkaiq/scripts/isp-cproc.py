#!/usr/bin/env python3
"""Compare the original ACP setter, publication and ISP32 result dispatch with Rust."""

import hashlib
import importlib
import json
import random
import struct
import subprocess

from differential import BASE, BINARY, HEAP, ROOT

OriginalColor = importlib.import_module("isp-color").OriginalColor
PIN = "ff4cb39532e145c2317ac426038a2d57c629940a91d0d8812014e12c9a3c4dc9"
SET = "_Z25rk_aiq_uapi_acp_SetAttribP17_RkAiqAlgoContextPK12acp_attrib_sb"
DISPATCH = "_ZN5RkCam11Isp32Params24convert3aResultsToIspCfgERN4XCam8SmartPtrINS_14SharedItemBaseEEEPvb"
CONTROLS = ("brightness", "contrast", "saturation", "hue")


class OriginalCproc(OriginalColor):
    def __init__(self):
        super().__init__()
        # Several file-local functions have this name. Select the ACP Thumb body.
        target = BASE + 0x11D149
        assert target in self.symbol_candidates["processing"]
        self.symbols["acp-processing"] = target

    def result(self, case):
        context, params, source, smart, proxy, vtable = [
            HEAP + n for n in (0, 0x10000, 0x20000, 0x30000, 0x40000, 0x5000C)
        ]
        acp, attrib, inp, out = [HEAP + n for n in (0x60000, 0x60100, 0x60200, 0x60300)]
        controls = bytes(case[key] for key in CONTROLS)
        enabled = int(case["enabled"])
        self.uc.mem_write(acp, bytes(8) + bytes([enabled]) + bytes(7))
        self.uc.mem_write(attrib, bytes(8) + controls)
        assert self.invoke(SET, [acp, attrib, 0]) == 0
        self.uc.mem_write(inp, struct.pack("<I", acp))
        self.uc.mem_write(out, struct.pack("<II", 0, source + 8))
        self.uc.mem_write(source, bytes(8) + bytes([0x55]) * 8)
        assert self.invoke("acp-processing", [inp, out]) == 0
        assert self.uc.mem_read(out, 1) == b"\x01"
        published = bytes([enabled]) + controls
        assert self.uc.mem_read(source + 8, 8) == published + bytes([0x55]) * 3
        # The next call without a setter leaves the destination alone.
        self.uc.mem_write(source + 8, bytes([0xAA]) * 8)
        assert self.invoke("acp-processing", [inp, out]) == 0
        assert self.uc.mem_read(out, 1) == b"\0"
        assert self.uc.mem_read(source + 8, 8) == bytes([0xAA]) * 8
        self.uc.mem_write(source + 8, published)
        self.uc.mem_write(context, bytes(0x3000))
        self.uc.mem_write(context, struct.pack("<I", vtable))
        self.uc.mem_write(vtable - 12, bytes(4))
        self.uc.mem_write(params, bytes([case["fill"]]) * 11145)
        self.uc.mem_write(smart, struct.pack("<II", proxy, 1))
        self.uc.mem_write(proxy, bytes(0x100))
        self.uc.mem_write(proxy + 100, struct.pack("<II", 26, 0))
        self.uc.mem_write(proxy + 0x6C, struct.pack("<I", source))
        assert self.invoke(DISPATCH, [context, smart, params, 0]) == 1
        return bytes(self.uc.mem_read(params, 11145))


def main():
    if not __debug__ or hashlib.sha256(BINARY.read_bytes()).hexdigest() != PIN:
        raise ValueError("Use the pinned library with assertions enabled")
    rng = random.Random(0x4350524F43)
    cases = []
    for enabled in (False, True):
        for i in range(256):
            case = dict(enabled=enabled, fill=i)
            case.update(
                zip(CONTROLS, (i, 255 - i, (i * 67) % 256, (i * 129 + 31) % 256))
            )
            cases.append(case)
        for fill in (0, 255):
            cases.append(
                dict(enabled=enabled, fill=fill, **dict.fromkeys(CONTROLS, 128))
            )
        for _ in range(64):
            cases.append(
                dict(
                    enabled=enabled,
                    fill=rng.randrange(256),
                    **{k: rng.randrange(256) for k in CONTROLS},
                )
            )
    fixture = ROOT / "firmware/rkaiq-rs/target/release/numeric-fixture"
    data = "".join(
        "isp-cproc " + json.dumps(c, separators=(",", ":")) + "\n" for c in cases
    )
    actual = subprocess.run(
        [str(fixture)], input=data, text=True, capture_output=True, check=True
    ).stdout.splitlines()
    arm = OriginalCproc()
    digest = hashlib.sha256()
    for i, (case, line) in enumerate(zip(cases, actual, strict=True)):
        expected = arm.result(case)
        if bytes.fromhex(line) != expected:
            raise AssertionError((i, case))
        digest.update(expected)
    report = dict(
        binarySha256=PIN,
        cases=len(cases),
        mismatches=0,
        concatenatedParametersSha256=digest.hexdigest(),
        coverage="Both enable states, every byte value per control, neutral and seeded mixed tuples. Full 11145-byte parameter comparison.",
        scope="Pinned ARM setter, dirty and clean processing, ISP32 dispatcher type 26 with controlled valid cast. Rust comparison starts at the published control values.",
        limits="Synthetic ACP context with explicit enable. No context creation, live update timing, pixel or hardware equivalence claim.",
    )
    (ROOT / "reverse-engineering/rkaiq/isp-cproc-equivalence.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    print(json.dumps(report))


if __name__ == "__main__":
    main()
