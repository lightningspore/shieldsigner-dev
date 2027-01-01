# SPDX-License-Identifier: MIT
"""Execute the ARM preview reductions and native crops, checking every pixel."""

import random
import struct
import subprocess
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_READ
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
)

ROOT = Path(__file__).resolve().parents[1]
SRC, DST, STACK, END = 0x200000, 0x300000, 0x400000, 0x500000


def compile_reducer(folder):
    entry = folder / 'entry.rs'
    entry.write_text(
        '''#![no_std]
#![no_main]
use core::slice::{from_raw_parts, from_raw_parts_mut};
#[path="LUMA_PATH"]
mod luma;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { loop {} }

#[no_mangle]
pub unsafe extern "C" fn check(src: *const u8, dst: *mut u8, op: usize) -> u32 {
    if op == 2 || op == 5 {
        luma::threshold(from_raw_parts(src, luma::HALF),
            from_raw_parts_mut(dst, luma::HALF + 640), op == 5);
    } else if op <= 1 || op == 3 || op == 4 {
        let rows = op >= 3;
        let n = luma::HALF + if rows { luma::ROWS } else { 0 };
        luma::reduce(from_raw_parts(src, luma::FULL), from_raw_parts_mut(dst, n),
            op == 1 || op == 4, rows);
    } else {
        return luma::crop(from_raw_parts(src, luma::FULL), from_raw_parts_mut(dst, luma::FULL),
            (op as *const luma::Window).read()) as u32;
    }
    1
}
'''.replace("LUMA_PATH", str(ROOT / 'src/qr/luma.rs'))
    )
    elf = folder / 'entry.elf'
    subprocess.run(
        [
            'mise',
            'exec',
            'rust@1.93.1',
            '--',
            'rustc',
            '--edition=2021',
            '--target=armv7a-none-eabi',
            '-Ctarget-cpu=cortex-a7',
            '-Copt-level=s',
            '-Cpanic=abort',
            '-Clto',
            '-Clink-arg=--entry=check',
            str(entry),
            '-o',
            str(elf),
        ],
        check=True,
    )
    with elf.open('rb') as file:
        image = ELFFile(file)
        return image.header.e_entry, [
            (s.header.p_vaddr, s.data())
            for s in image.iter_segments()
            if s.header.p_type == 'PT_LOAD'
        ]


def expected(data, bin2):
    if not bin2:
        return b''.join(data[i : i + 640 : 2] for i in range(0, len(data), 1280))
    return bytes(
        (data[i] + data[i + 1] + data[i + 640] + data[i + 641] + 2) // 4
        for row in range(0, len(data), 1280)
        for i in range(row, row + 640, 2)
    )


def local_reference(image, confirm):
    # Independent integral image with a zero boundary for clipped windows.
    w, h = 320, 240
    radius = 10 if confirm else 9
    totals = [[0] * (w + 1)]
    for y in range(h):
        row, running = [0], 0
        for x in range(w):
            running += image[y * w + x]
            row.append(running + totals[-1][x + 1])
        totals.append(row)
    out = bytearray(w * h)
    for y in range(h):
        top, bottom = max(y - radius, 0), min(y + radius + 1, h)
        for x in range(w):
            left, right = max(x - radius, 0), min(x + radius + 1, w)
            total = totals[bottom][right] - totals[bottom][left]
            total -= totals[top][right] - totals[top][left]
            i = y * w + x
            out[i] = 0 if (image[i] + confirm) * (bottom - top) * (right - left) < total else 255
    return out


def main():
    with tempfile.TemporaryDirectory() as temp:
        entry, segments = compile_reducer(Path(temp))
    arm = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    low = min(addr for addr, _ in segments) & ~4095
    high = max(addr + len(data) for addr, data in segments)
    arm.mem_map(low, (high - low + 4095) & ~4095)
    for addr, data in segments:
        arm.mem_write(addr, data)
    arm.mem_map(SRC, 0x4C000, UC_PROT_READ)
    arm.mem_map(DST, 0x4C000)
    arm.mem_map(STACK, 0x10000)
    rng = random.Random(0x3336)
    cases = 0
    guard = b'\xa5' * 16

    def execute(source, dest, operation):
        for reg, value in (
            (UC_ARM_REG_R0, source),
            (UC_ARM_REG_R1, dest),
            (UC_ARM_REG_R2, operation),
            (UC_ARM_REG_LR, END),
            (UC_ARM_REG_SP, STACK + 0x10000),
        ):
            arm.reg_write(reg, value)
        arm.emu_start(entry, END, timeout=5000000, count=10000000)
        if arm.reg_read(UC_ARM_REG_PC) != END:
            raise AssertionError('ARM routine did not return')
        return arm.reg_read(UC_ARM_REG_R0)

    for image in [bytes(307200), b'\xff' * 307200, bytes(range(256)) * 1200, rng.randbytes(307200)]:
        for bin2 in (False, True):
            result = expected(image, bin2)
            for offset in (0, 1, 4):
                arm.mem_write(SRC + offset, image)
                arm.mem_write(DST, guard + bytes(76800) + guard)
                if (
                    execute(SRC + offset, DST + 16, int(bin2)) != 1
                    or arm.mem_read(DST, 76832) != guard + result + guard
                ):
                    raise AssertionError((cases, offset, bin2))
                cases += 1
                arm.mem_write(DST, guard + bytes(76800 + 1280) + guard)
                if (
                    execute(SRC + offset, DST + 16, 3 + int(bin2)) != 1
                    or arm.mem_read(DST, 76816) != guard + result
                    or arm.mem_read(DST + 76816 + 1280, 16) != guard
                ):
                    raise AssertionError(('row buffer', cases, offset, bin2))
                cases += 1
    print('PASS', cases, 'ARM reductions,', cases * 76800, 'pixels and destination guards')

    image = rng.randbytes(640 * 480)
    arm.mem_write(SRC, image)
    windows = [(0, 0, 640, 480), (600, 440, 40, 40), (0, 0, 40, 40)]
    for _ in range(32):
        x, y = rng.randrange(0, 601, 8), rng.randrange(441)
        windows.append((x, y, rng.randrange(40, 641 - x, 8), rng.randrange(40, 481 - y)))
    for x, y, w, h in windows:
        raw = b''.join(image[i : i + w] for i in range(640 * y + x, 640 * (y + h) + x, 640))
        for inverted in (0, 1):
            arm.mem_write(STACK, struct.pack('<5I', x, y, w, h, inverted))
            arm.mem_write(DST, guard + bytes(w * h) + guard)
            result = raw.translate(bytes(reversed(range(256)))) if inverted else raw
            if (
                execute(SRC, DST + 16, STACK) != 1
                or arm.mem_read(DST, w * h + 32) != guard + result + guard
            ):
                raise AssertionError((x, y, w, h, inverted))
    invalid = [
        (0, 0, 0, 0),
        (0, 0, 32, 40),
        (0, 0, 40, 39),
        (1, 0, 40, 40),
        (0, 0, 41, 40),
        (608, 440, 40, 40),
        (600, 441, 40, 40),
        (0xFFFFFFF8, 0, 40, 40),
        (8, 0, 0xFFFFFFF8, 40),
    ]
    untouched = guard * (640 * 480 // 16 + 2)
    arm.mem_write(DST, untouched)
    for rect in invalid:
        arm.mem_write(STACK, struct.pack('<5I', *rect, 0))
        if execute(SRC, DST + 16, STACK) or arm.mem_read(DST, len(untouched)) != untouched:
            raise AssertionError(rect)
    arm.mem_write(STACK, struct.pack('<5I', 0, 0, 40, 40, 0))
    if execute(SRC + 1, DST + 16, STACK) or execute(SRC, DST + 20, STACK):
        raise AssertionError('Unaligned crop accepted')
    print('PASS', 2 * len(windows), 'ARM crops,', len(invalid) + 2, 'rejected inputs')

    plane = 320 * 240
    for image in [bytes(plane), b'\xff' * plane, bytes(range(256)) * 300, rng.randbytes(plane)]:
        arm.mem_write(SRC, image)
        for op in (2, 5):
            arm.mem_write(DST, guard + b'\x55' * (plane + 640) + guard)
            if (
                execute(SRC, DST + 16, op) != 1
                or arm.mem_read(DST, plane + 16) != guard + local_reference(image, op == 5)
                or arm.mem_read(DST + 16 + plane + 640, 16) != guard
            ):
                raise AssertionError('Local threshold mismatch')
    print('PASS', 8 * plane, 'locally thresholded pixels and scratch guards')


if __name__ == '__main__':
    main()
