# SPDX-License-Identifier: MIT
"""Check completed ISP copies, RGB565 previews and QR pixels on emulated ARM."""

import random
import struct
import subprocess
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_READ, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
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
#[path="COPY_PATH"]
mod isp_copy;
#[allow(dead_code)]
#[path="RGB_PATH"]
mod rgb565;
#[path="LUMA_PATH"]
mod luma;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { loop {} }

#[no_mangle]
pub unsafe extern "C" fn check(src: *const u8, dst: *mut u8, op: usize, area: *const u8) -> u32 {
    if op == 18 || op == 19 {
        let win = area.cast::<luma::Window>().read();
        let Some(n) = win.reduced_len() else { return 0 };
        let input = from_raw_parts(src, rgb565::FRAME_BYTES);
        let (y, uv) = input.split_at(luma::FULL);
        let scratch = from_raw_parts_mut(dst, n + luma::ROWS);
        luma::reduce(y, scratch, true, true, win);
        let (plane, row) = scratch.split_at_mut(n);
        luma::blue_contrast(uv, plane, row, win, op == 19);
    } else if op == 16 || op == 17 {
        let n = if op == 16 { 115200 } else { 153600 };
        return rgb565::lvgl_frame(from_raw_parts(src, rgb565::FRAME_BYTES),
            from_raw_parts_mut(dst, n), isp_copy::copy_bytes).is_ok() as u32;
    } else if op == 15 {
        let n = area.cast::<u32>().read() as usize;
        isp_copy::copy_bytes(from_raw_parts(src, n), from_raw_parts_mut(dst, n));
    } else if (8..=14).contains(&op) {
        let win = area.cast::<luma::Window>().read();
        let Some(n) = win.reduced_len() else { return 0 };
        let input = from_raw_parts(src, n);
        if op == 8 {
            luma::smooth(input, from_raw_parts_mut(dst, n), win.width as usize);
        } else {
            let (r, bias) = [(9,0), (10,1), (7,-1), (8,0), (9,-1), (10,0)][op-9];
            luma::threshold(input, from_raw_parts_mut(dst, n + 640), win.width as usize, r, bias);
        }
    } else if op <= 1 || op == 3 || op == 4 {
        let rows = op >= 3;
        let n = luma::HALF + if rows { luma::ROWS } else { 0 };
        luma::reduce(from_raw_parts(src, luma::FULL), from_raw_parts_mut(dst, n),
            op == 1 || op == 4, rows, luma::REDUCED_FRAME);
    } else if op == 6 || op == 7 {
        let win = area.cast::<luma::Window>().read();
        let Some(n) = win.reduced_len() else { return 0 };
        luma::reduce(from_raw_parts(src, luma::FULL),
            from_raw_parts_mut(dst, n + luma::ROWS), op == 7, true, win);
    } else {
        return luma::crop(from_raw_parts(src, luma::FULL), from_raw_parts_mut(dst, luma::FULL),
            (op as *const luma::Window).read()) as u32;
    }
    1
}
'''.replace("LUMA_PATH", str(ROOT / 'src/qr/luma.rs'))
        .replace("COPY_PATH", str(ROOT / 'src/isp_copy.rs'))
        .replace("RGB_PATH", str(ROOT / 'src/rgb565.rs'))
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
            '--cfg=feature="native-ui"',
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


def lvgl_reference(frame, width):
    output = bytearray()
    for row in range(240):
        for x in range(320 - width, 320 + width, 2):
            y = frame[1280 * row + x] - 16
            uv = 307200 + 640 * row + x
            u, v = frame[uv] - 128, frame[uv + 1] - 128
            r = min(255, max(0, (298 * y + 409 * v + 128) // 256))
            g = min(255, max(0, (298 * y - 100 * u - 208 * v + 128) // 256))
            b = min(255, max(0, (298 * y + 516 * u + 128) // 256))
            output.extend(struct.pack('<H', (r // 8) * 2048 + (g // 4) * 32 + b // 8))
    return bytes(output)


def expected(data, bin2):
    if not bin2:
        return b''.join(data[i : i + 640 : 2] for i in range(0, len(data), 1280))
    return bytes(
        (data[i] + data[i + 1] + data[i + 640] + data[i + 641] + 2) // 4
        for row in range(0, len(data), 1280)
        for i in range(row, row + 640, 2)
    )


def smooth_reference(image, w):
    h = len(image) // w
    result = bytearray(image)
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            i = y * w + x
            cross = image[i - w] + image[i + w] + image[i - 1] + image[i + 1]
            corners = sum(image[i + j] for j in (-w - 1, -w + 1, w - 1, w + 1))
            result[i] = (4 * image[i] + 2 * cross + corners + 8) // 16
    return bytes(result)


def local_reference(image, w, radius, bias):
    # Independent integral image with a zero boundary for clipped windows.
    h = len(image) // w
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
            out[i] = 0 if (image[i] + bias) * (bottom - top) * (right - left) < total else 255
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
    arm.mem_map(SRC, 0x71000, UC_PROT_READ)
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
            (UC_ARM_REG_R3, STACK),
            (UC_ARM_REG_LR, END),
            (UC_ARM_REG_SP, STACK + 0x10000),
        ):
            arm.reg_write(reg, value)
        arm.emu_start(entry, END, timeout=5000000, count=10000000)
        if arm.reg_read(UC_ARM_REG_PC) != END:
            raise AssertionError('ARM routine did not return')
        return arm.reg_read(UC_ARM_REG_R0)

    # Include the 13,040-byte ISP statistics snapshot and its 16-byte tail.
    sizes = (0, 1, 8, 31, 32, 33, 480, 640, 1280, 13040)
    offsets = ((0, 0), (1, 0), (0, 1), (4, 4))
    sample = bytes(range(256)) * 51
    for length in sizes:
        arm.mem_write(STACK, struct.pack('<I', length))
        data = sample[:length]
        for source_offset, target_offset in offsets:
            arm.mem_write(SRC + source_offset, sample)
            arm.mem_write(DST + target_offset, guard + bytes(length) + guard)
            if (
                execute(SRC + source_offset, DST + 16 + target_offset, 15) != 1
                or arm.mem_read(DST + target_offset, length + 32) != guard + data + guard
            ):
                raise AssertionError(('ISP copy', length, source_offset, target_offset))
    print('PASS', len(sizes) * len(offsets), 'ARM ISP copies and destination guards')

    frame = random.Random(565).randbytes(460800)
    pixels = 0
    for op, width in [(16, 240), (17, 320)]:
        result = lvgl_reference(frame, width)
        n = len(result)
        for source_offset, target_offset in offsets:
            arm.mem_write(SRC + source_offset, frame)
            arm.mem_write(DST + target_offset, guard + bytes(n) + guard)
            if (
                execute(SRC + source_offset, DST + 16 + target_offset, op) != 1
                or arm.mem_read(DST + target_offset, n + 32) != guard + result + guard
            ):
                raise AssertionError(('LVGL', width, source_offset, target_offset))
            pixels += n // 2
    print('PASS', pixels, 'ARM LVGL RGB565 pixels and destination guards')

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

    # Reducing a tracked region must give the same result as cropping a
    # scalar reduction of the complete frame, including at the far edge.
    tracked = [(0, 0, 40, 40), (280, 200, 40, 40), (8, 29, 192, 171), (0, 1, 320, 238)]
    for bin2 in (False, True):
        reduced = expected(image, bin2)
        for x, y, w, h in tracked:
            result = b''.join(reduced[j * 320 + x : j * 320 + x + w] for j in range(y, y + h))
            arm.mem_write(STACK, struct.pack('<5I', x, y, w, h, 0))
            for offset in (0, 1):
                arm.mem_write(SRC + offset, image)
                arm.mem_write(DST, guard + bytes(w * h + 1280) + guard)
                if (
                    execute(SRC + offset, DST + 16, 6 + int(bin2)) != 1
                    or arm.mem_read(DST, w * h + 16) != guard + result
                    or arm.mem_read(DST + w * h + 1296, 16) != guard
                ):
                    raise AssertionError(('reduced window', offset, x, y, w, h, bin2))
    arm.mem_write(DST, untouched)
    for rect in [*invalid, (288, 0, 40, 40), (0, 201, 40, 40)]:
        arm.mem_write(STACK, struct.pack('<5I', *rect, 0))
        if execute(SRC, DST + 16, 7) or arm.mem_read(DST, len(untouched)) != untouched:
            raise AssertionError(('invalid reduced window', rect))
    print('PASS', 4 * len(tracked), 'ARM tracked reductions and scratch guards')

    # NV12 Cb is the first byte of each interleaved pair. Compare against a
    # full scalar conversion before cropping, including unaligned inputs.
    uv = rng.randbytes(320 * 240 * 2)
    regions = [(0, 0, 320, 240), *tracked]
    for op, weight in ((18, 4), (19, 2)):
        lifted = bytes(
            max(0, min(255, y + weight * (u - 140)))
            for y, u in zip(expected(image, True), uv[::2], strict=True)
        )
        for x, y, w, h in regions:
            result = b''.join(lifted[j * 320 + x : j * 320 + x + w] for j in range(y, y + h))
            arm.mem_write(STACK, struct.pack('<5I', x, y, w, h, 0))
            for offset in (0, 1):
                arm.mem_write(SRC + offset, image + uv)
                arm.mem_write(DST, guard + bytes(w * h + 1280) + guard)
                if (
                    execute(SRC + offset, DST + 16, op) != 1
                    or arm.mem_read(DST, w * h + 16) != guard + result
                    or arm.mem_read(DST + w * h + 1296, 16) != guard
                ):
                    raise AssertionError(('color window', weight, offset, x, y, w, h))
    print('PASS', 4 * len(regions), 'ARM Cb contrast windows and scratch guards')

    plane = 320 * 240
    pixels = 0
    for w, image in [
        (320, bytes(plane)),
        (320, b'\xff' * plane),
        (320, bytes(range(256)) * 300),
        (320, rng.randbytes(plane)),
        (40, rng.randbytes(40 * 40)),
        (136, rng.randbytes(136 * 151)),
    ]:
        n = len(image)
        arm.mem_write(STACK, struct.pack('<5I', 0, 0, w, n // w, 0))
        arm.mem_write(SRC, image)
        arm.mem_write(DST, guard + bytes(n) + guard)
        smooth = smooth_reference(image, w)
        if execute(SRC, DST + 16, 8) != 1 or arm.mem_read(DST, n + 32) != guard + smooth + guard:
            raise AssertionError(('smoothing', w, n))
        for op, (r, bias) in enumerate([(9, 0), (10, 1), (7, -1), (8, 0), (9, -1), (10, 0)], 9):
            source = image if op <= 10 else smooth
            arm.mem_write(SRC, source)
            arm.mem_write(DST, guard + b'\x55' * (n + 640) + guard)
            if (
                execute(SRC, DST + 16, op) != 1
                or arm.mem_read(DST, n + 16) != guard + local_reference(source, w, r, bias)
                or arm.mem_read(DST + 16 + n + 640, 16) != guard
            ):
                raise AssertionError(('local threshold', w, n, op))
            pixels += n
    print('PASS', pixels, 'locally thresholded pixels, smoothing and scratch guards')


if __name__ == '__main__':
    main()
