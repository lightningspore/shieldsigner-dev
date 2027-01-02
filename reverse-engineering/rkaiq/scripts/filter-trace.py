# SPDX-License-Identifier: MIT
"""Reproduce Full Pico filter words without touching the board.

Use the original GPL driver from its pinned Git object only inside a
temporary host executable. The numeric fixture produces packed ISP32
parameters from the SC3336 calibration. No driver code enters firmware.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "baremetal/.tools"
FIXTURE = ROOT / "firmware/rkaiq-rs/target/release/numeric-fixture"
SDK = "0b5c1f30ca6333b7ec5af70d26511da9ef8d39af"
IQ_HASH = "8c816c0f83c6d4d951d5d4335e9c63a0893cd4f99c501f3f3558bbbca9d2c94a"
TRACE_HASH = "de02da76263d80972b2787239b69fee1def5dd34366b8924fbd5178cde749653"
ISOS = (50, 200, 800, 1600, 3200, 6400, 12800)
# Scene key, packed offset and size, register page, writes per configuration.
FILTERS = {
    "ynr": ("ynr_v22", 0x2966, 162, 0x2700, 38),
    "cnr": ("cnr_v30", 0x2A08, 59, 0x2800, 17),
    "sharp": ("sharp_v33", 0x2A43, 175, 0x2900, 33),
}

# Model the driver's reads at configuration time. YNR and SHARP gain bit
# zero in a later enable operation. CNR configuration sees an enabled CNR
# with GAIN off, which selects the driver's global gain compensation.
SHIM = r"""
#include <stdint.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define BIT(n) (1U << (n))
#define GENMASK(h,l) ((~0U >> (31-(h))) & (~0U << (l)))
#define ISP_V32 32
#define ISP_V32_L 33
#define ISP32_MODULE_EN 1
#define ISP_PACK_2SHORT(a,b) ((u32)(u16)(a) | ((u32)(u16)(b)<<16))
#define ISP_PACK_4BYTE(a,b,c,d) ((u32)(u8)(a) | ((u32)(u8)(b)<<8) | ((u32)(u8)(c)<<16) | ((u32)(u8)(d)<<24))
#define ISP32_CNR_SIGMA_Y_NUM 13
#define ISP32_CNR_GAUS_COE_NUM 6
#define ISP32_YNR_XY_NUM 17
#define ISP32_YNR_NLM_COE_NUM 6
#define ISP32_SHARP_X_NUM 7
#define ISP32_SHARP_Y_NUM 8
#define ISP32_SHARP_GAUS_COEF_NUM 6
#define ISP32_SHARP_GAIN_ADJ_NUM 14
#define ISP32_SHARP_STRENGTH_NUM 22
struct device {int isp_ver;};
struct rkisp_isp_params_vdev {struct device *dev;};
#define isp3_param_read(dev,offset,id) ((offset)==ISP3X_CNR_CTRL)
#define isp3_param_write(dev,value,offset,id) printf("%u %u\n",(u32)(offset),(u32)(value))
"""


def source(path):
    return subprocess.check_output(
        [
            "git",
            "-C",
            TOOLS / "kernel-reference",
            "show",
            f"{SDK}:sysdrv/source/kernel/{path}",
        ],
        text=True,
    )


def compile_driver(exe):
    base = "drivers/media/platform/rockchip/isp/"
    regs = source(base + "regs_v3x.h")
    driver = source(base + "isp_params_v32.c")
    uapi = source("include/uapi/linux/rk-isp32-config.h")
    code = [SHIM]
    code.extend(
        line
        for line in regs.splitlines()
        if re.match(r"#define ISP(?:3X|32L?)_(?:YNR|CNR|SHARP|GAIN)_", line)
    )
    main = [
        "int main(void) {",
        "struct device d={ISP_V32}; struct rkisp_isp_params_vdev v={&d};",
    ]
    for name, (_, _, size, _, _) in FILTERS.items():
        tag = f"struct isp32_{name}_cfg"
        start = uapi.index(tag + " {")
        code.append(
            uapi[start : uapi.index(";", uapi.index("} __attribute__", start)) + 1]
        )
        start = driver.index(f"isp_{name}_config(")
        code.append(
            "static void\n"
            + driver[start : driver.index(f"static void\nisp_{name}_enable(", start)]
        )
        main.extend(
            [
                f'{tag} {name}; _Static_assert(sizeof({name})=={size}, "packed {name} size");',
                f"if (fread(&{name},1,{size},stdin)!={size}) return 1;",
                f"isp_{name}_config(&v,&{name},0);",
            ]
        )
    main.append("return 0;}")
    subprocess.run(
        ["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
        input="\n".join(code + main),
        text=True,
        check=True,
    )


def fixture(command, requests):
    data = "".join(
        command + " " + json.dumps(req, separators=(",", ":")) + "\n"
        for req in requests
    )
    results = subprocess.check_output([FIXTURE], input=data, text=True).splitlines()
    if len(results) != len(requests):
        raise ValueError(f"Incomplete {command} output")
    return results


def packed(scene, name):
    key, offset, size, _, _ = FILTERS[name]
    frames = [
        {
            "seconds": 0.01,
            "gains": [iso / 50, 1, 1],
            "blc": 1,
            "snr": 0,
            "gray": False,
            "force": True,
        }
        for iso in ISOS
    ]
    request = {"calibration": scene[key], "geometry": [2304, 1296], "frames": frames}
    rows = json.loads(fixture(name + "-frames", [request])[0])
    if len(rows) != len(ISOS) or not all(r["updated"] for r in rows):
        raise ValueError(f"Incomplete calibration sequence for {name}")
    records = [{"result": r["result"], "parameters": "00" * 11145} for r in rows]
    return [
        bytes.fromhex(r)[offset : offset + size]
        for r in fixture("isp-" + name, records)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, help="Write checked register pairs to a new JSON file"
    )
    args = parser.parse_args()
    iq = (TOOLS / "sc3336-iq.json").read_bytes()
    if sys.byteorder != "little" or hashlib.sha256(iq).hexdigest() != IQ_HASH:
        raise SystemExit(
            "Expected a little-endian host and the pinned SC3336 calibration"
        )
    scene = json.loads(iq)["main_scene"][0]["sub_scene"][0]["scene_isp32"]
    params = {name: packed(scene, name) for name in FILTERS}
    trace = {name: {} for name in FILTERS}
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "trace"
        compile_driver(exe)
        for i, iso in enumerate(ISOS):
            data = b"".join(params[name][i] for name in FILTERS)
            lines = subprocess.check_output([exe], input=data).splitlines()
            writes = [tuple(map(int, line.split())) for line in lines]
            for name, (_, _, _, page, count) in FILTERS.items():
                block, writes = writes[:count], writes[count:]
                if len(dict(block)) != count or any(
                    o & 3 or o & ~255 != page for o, _ in block
                ):
                    raise ValueError(f"Unexpected {name} register layout at ISO {iso}")
                trace[name][str(iso)] = block
            if writes:
                raise ValueError("Unexpected register writes")
    encoded = json.dumps(trace, sort_keys=True, separators=(",", ":"))
    if hashlib.sha256(encoded.encode()).hexdigest() != TRACE_HASH:
        raise SystemExit("Register sequence differs from the measured RAM profiles")
    if args.output:
        with args.output.open("x") as stream:
            print(encoded, file=stream)
    print(f"Verified {len(ISOS)} ISO settings, 38 YNR + 17 CNR + 33 SHARP words each")


if __name__ == "__main__":
    main()
