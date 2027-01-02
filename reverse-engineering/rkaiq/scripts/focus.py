#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare ISP32A focus data and recover fixed SC3336 measurement settings.

This runs the original single-ISP ARM paths with synthetic statistics, an
explicitly selected AF table, fixed windows and no lens or BLC correction.
The buffer access stubs are shared with the AWB test. libgcc division runs
in a second emulator. Host log/ceil are the only math substitutes.
"""

import argparse
import hashlib
import json
import math
import struct
import subprocess

from differential import BASE, BINARY, HEAP, ROOT, OriginalArm, regs
from statistics import OriginalStatistics  # Local AWB/ISP32 harness.

CACHE = ROOT / ".tools/reverse-engineering"
RUNTIME = CACHE / "uclibc-runtime/libgcc_s.so.1"
IQ = CACHE / "iqfiles/sc3336_CMK-OT2119-PC1_30IRC-F16.json"
ARM_CONFIG = "_ZL18AfUpdateMeasCfgV31P11AfContext_sP10AfConfig_s.isra.7"
ARM_CONVERT = (
    "_ZN5RkCam11Isp32Params25convertAiqAfToIsp32ParamsER20isp32_isp_params_cfg"
    "RK25rk_aiq_af_algo_meas_v31_tb"
)
ARM_TRANSLATE = (
    "_ZN5RkCam26RkAiqResourceTranslatorV3216translateAfStatsERKN4XCam8SmartPtr"
    "INS1_11VideoBufferEEERNS2_INS_15SharedItemProxyI12RkAiqAfStatsEEEE"
)
WINDOWS = (612, 108, 1080, 1080, 1104, 600, 96, 96)
TABLE = ROOT / "baremetal/src/isp_focus_table.rs"


def calibration_row(row):
    """Pinned AF V31 source stride 0xd0. Offsets are relative to one table row."""
    data = bytearray(208)

    def put(offset, fmt, *args):
        struct.pack_into("<" + fmt, data, offset, *args)

    assert row["dnscl_mode"] == "CalibDbV2_AF_DNSCL_1"
    put(0, "IBBH", row["tbl_idx"], row["from_awb"], row["from_ynr"], row["afmThres"])
    put(
        8,
        "17h9hIffB",
        *row["gammaY"],
        *row["gaus_coe"],
        1,
        row["v1fv_reliable"],
        row["v2fv_reliable"],
        row["v1_fir_sel"],
    )
    for i in (0, 1):
        v, h = f"v{i + 1}_", f"h{i + 1}_"
        put(
            0x4C + i * 20,
            "ff6h",
            *row[v + "band"],
            *row[v + "iir_coe"],
            *row[v + "fir_coe"],
        )
        put(
            0x74 + i * 32,
            "ff12h",
            *row[h + "band"],
            *row[h + "iir1_coe"],
            *row[h + "iir2_coe"],
        )
    put(0xB4, "B", row["ldg_en"])
    for start, prefix, side in (
        (0xB5, "ve", "l"),
        (0xBA, "ve", "h"),
        (0xBE, "ho", "l"),
        (0xC2, "ho", "h"),
    ):
        put(
            start,
            "BB",
            row[f"{prefix}_ldg_lumth_{side}"],
            row[f"{prefix}_ldg_gain_{side}"],
        )
        put((start + 3) & ~1, "H", row[f"{prefix}_ldg_gslp_{side}"])
    put(
        0xC6,
        "HHHf",
        row["v_fv_thresh"],
        row["h_fv_thresh"],
        row["highlit_thresh"],
        row["v_fv_ratio"],
    )
    return bytes(data)


class FocusArm(OriginalStatistics):
    def __init__(self):
        super().__init__()
        self.libgcc = OriginalArm(RUNTIME)
        self.shifts = []

    def hook(self, uc, address, size, user):
        if address == BASE + 0xFB0D0:  # AfCalcIIRShift
            self.shifts.append(
                (uc.reg_read(regs.UC_ARM_REG_R0), uc.reg_read(regs.UC_ARM_REG_R1))
            )
        name = self.stubs.get(address)
        if name == "__aeabi_idiv":
            args = [uc.reg_read(r) for r in (regs.UC_ARM_REG_R0, regs.UC_ARM_REG_R1)]
            uc.reg_write(regs.UC_ARM_REG_R0, self.libgcc.invoke(name, args))
        elif name in ("log", "ceil"):
            (value,) = struct.unpack(
                "<d", struct.pack("<Q", uc.reg_read(regs.UC_ARM_REG_D0))
            )
            (bits,) = struct.unpack("<Q", struct.pack("<d", getattr(math, name)(value)))
            uc.reg_write(regs.UC_ARM_REG_D0, bits)
        else:
            return super().hook(uc, address, size, user)
        uc.reg_write(regs.UC_ARM_REG_PC, uc.reg_read(regs.UC_ARM_REG_LR))

    def configure(self, rows, index):
        config, table, out, obj = (HEAP + i for i in (0x8000, 0xA000, 0x10000, 0x20000))
        write = self.uc.mem_write
        write(HEAP, bytes(0x25000))
        write(HEAP + 0x2958, struct.pack("<8H", *WINDOWS))
        write(HEAP + 0x339C, struct.pack("<I", index))
        write(config + 0x648, struct.pack("<II", table, len(rows)))
        write(table, b"".join(map(calibration_row, rows)))
        self.shifts.clear()
        self.invoke(ARM_CONFIG, [HEAP, config])
        assert self.shifts == [(1080 * 1080 // 2 // 225, 1)]
        # The caller owns module enable, tap selector and window count.
        write(HEAP + 0x33AC, bytes([1, 0]))
        write(HEAP + 0x33CB, bytes([2]))
        # Virtual base offset of zero for the converter's private cache copy.
        write(obj, struct.pack("<I", obj + 0x4000))
        self.invoke(ARM_CONVERT, [obj, out, HEAP + 0x33AC, 1])
        params = bytes(self.uc.mem_read(out, 0x4B0))
        assert struct.unpack_from("<3Q", params) == (0x220000,) * 3
        assert params[0x2A] == 1 and params[0x31] == 0
        assert struct.unpack_from("<8H", params, 0x3E) == WINDOWS
        assert struct.unpack_from("<4H", params, 0x487) == WINDOWS[:4]
        return params

    def translate(self, data):
        context, raw, out, smart, _, control = self.prepare_buffer(data)
        # The synthetic buffer proxy also backs get_v4l2_userptr in this harness.
        # Leave its optional AF metadata pointer empty, outside the AF DMA region.
        self.uc.mem_write(raw + 0x78, bytes(8))
        rc = self.invoke(ARM_TRANSLATE, [context, 0, smart])
        assert bytes(self.uc.mem_read(control + 4, 4)) == struct.pack("<I", 100)
        valid, frame = struct.unpack("<II", self.uc.mem_read(out + 0x165C, 8))
        if rc:
            assert rc == 1 and not valid
            return "missing"
        assert valid == 1
        planes = struct.unpack("<900I", self.uc.mem_read(out + 0x398, 3600))
        sums = [sum(planes[i : i + 225]) for i in range(0, 900, 225)]
        return " ".join(map(str, [frame, *sums]))


def compare(arm):
    inputs, expected = [], []
    for seed in range(36):
        state, data = seed, bytearray(13040)
        for i in range(len(data)):
            state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
            data[i] = state >> 24
        for mask in (0x40, 0x7FE0, 0x7FA0, 0):
            struct.pack_into("<I", data, 0x32E0, mask)
            inputs.append(f"focus-sums {seed} {mask}")
            expected.append(arm.translate(bytes(data)))
    binary = ROOT / "firmware/rkaiq-rs/target/release/numeric-fixture"
    actual = subprocess.run(
        [binary],
        input="\n".join(inputs) + "\n",
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    assert actual.stdout.splitlines() == expected, (
        "Rust and original ARM focus results differ"
    )
    print(
        f"PASS: {len(expected)} ISP32 focus frames, {expected.count('missing')} missing, four 64-bit sums on each valid frame"
    )


def hardware_table(params):
    """Pack one pinned full-ISP32 profile as in isp_rawaf_config (isp_params_v32.c).

    Keep RAWAE1 independent. No AF→AE window reassignment, interrupt lines,
    motor, or changes to the ISP input selector.
    """

    def half(offset):
        return struct.unpack_from("<H", params, offset)[0]

    def word(offset):
        return struct.unpack_from("<I", params, offset)[0]

    # Table 1 enables gamma, Gaussian, FIR select, H/V IIR, 8-bit
    # accumulation, luma-dependent gain and downscale mode 1.
    assert params[0x1C:0x32] == bytes.fromhex(
        "00020001010101010101000000000100000001000000"
    )
    assert not any(params[0x4E:0x58]) and not any(params[0x5A:0x63])
    writes = {}
    for i in range(4):
        at = 0x3E + i * 4
        writes[4 + i * 4] = half(at) << 16 | half(at + 2)
    writes.update({0x14: 0, 0x1C: half(0x58), 0x20: 0, 0x24: 0})
    for i in range(8):
        writes[0x34 + i * 4] = word(0x6C + i * 4)
    writes[0x54] = half(0x8C)
    writes[0x5C] = word(0x8E)
    for i in range(4):
        for j in range(3):
            writes[0x60 + i * 16 + j * 4] = word(0xA2 + i * 12 + j * 4)
        writes[0x6C + i * 16] = word(0x92 + i * 4)
    for offset, source in ((0xA0, 0xD2), (0xB0, 0xDE)):
        for i in range(3):
            at = source + i * 2
            writes[offset + i * 4] = half(at) | half(at + 6) << 16
    writes.update(
        {0xC0: word(0x63), 0xC4: word(0x67), 0xC8: params[0x6B], 0xD0: half(0xEA)}
    )
    writes[0] = 0x100FF  # Enable last. Clear ae_mode (bit 12) deliberately.
    labels = {
        4: "Windows A and B",
        0x14: "Interrupt lines, threshold and shifts",
        0x34: "Gamma",
        0x5C: "H/V thresholds",
        0x60: "Horizontal IIR pairs and luma curves",
        0xA0: "Vertical IIR and FIR pairs",
        0xC0: "Gaussian and highlight threshold",
        0: "Start with independent exposure measurement",
    }
    lines = [
        "// SPDX-License-Identifier: MIT",
        "// Fixed SC3336 AF V31 table 1. Generated by reverse-engineering/rkaiq/scripts/focus.py.",
        "// Use mise run camera:rust:focus to check against the pinned ARM library.",
        "pub const WRITES: &[(usize, u32)] = &[",
    ]
    for offset, value in writes.items():
        if offset in labels:
            lines.append("    // " + labels[offset])
        lines.append(f"    (0x{0x4D00 + offset:04x}, 0x{value:08x}),")
    return "\n".join([*lines, "];", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write-table",
        action="store_true",
        help="Regenerate the optional Full Pico RAWAF register list",
    )
    args = parser.parse_args()
    for path, digest in (
        (BINARY, "ff4cb39532e145c2317ac426038a2d57c629940a91d0d8812014e12c9a3c4dc9"),
        (RUNTIME, "421df6d09247848a7f733d25ef45b726bc6366c8fc12be84751f6b408c1d92cd"),
        (IQ, "8c816c0f83c6d4d951d5d4335e9c63a0893cd4f99c501f3f3558bbbca9d2c94a"),
    ):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path
    scene = json.loads(IQ.read_bytes())["main_scene"][0]["sub_scene"][0]["scene_isp32"]
    rows = scene["af_v31"]["TuningPara"]["meascfg_tbl"]
    arm = FocusArm()
    digests = [
        "65c7878b45df171cbf0838e0010949acdc2750bdba5be6dadc39427beefba128",
        "7948490e5fc1764dffcb64bd22ade7bd33e7d9d6b1a1340a00abb5532239a43e",
    ]
    for i, digest in enumerate(digests):
        params = arm.configure(rows, i)
        assert hashlib.sha256(params[0x1C:0xF4]).hexdigest() == digest
    table = hardware_table(params)
    compare(arm)
    if args.write_table:
        TABLE.write_text(table)
    assert TABLE.read_text() == table, "Full Pico focus registers differ from reference"
    print("PASS: both 216-byte ARM RAWAF records and the independent metering table")


if __name__ == "__main__":
    main()
