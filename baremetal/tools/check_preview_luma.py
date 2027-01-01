# SPDX-License-Identifier: MIT
"""Execute the real Thumb luma reducer in Unicorn and check every output pixel."""

import json
import random
import subprocess
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_READ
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
    config = json.loads((ROOT / 'cxx-toolchain.json').read_text())
    compiler = ROOT / '.tools' / config['directory'] / 'bin/arm-none-eabi-g++'
    entry = folder / 'entry.cpp'
    entry.write_text('''#include "preview_luma.h"
extern "C" void check(const uint8_t* src, uint8_t* dst, unsigned bin2) {
    preview_luma::reduce(src, dst, bin2);
}
''')
    elf = folder / 'entry.elf'
    subprocess.run(
        [
            str(compiler),
            '-Os',
            '-mthumb',
            '-mcpu=cortex-a7',
            '-mfloat-abi=soft',
            '-mno-unaligned-access',
            '-std=c++20',
            '-fno-exceptions',
            '-nostdlib',
            '-Wl,-Ttext=0x10000,-e,check',
            '-I' + str(ROOT / 'qr'),
            str(entry),
            '-o',
            str(elf),
        ],
        check=True,
    )
    with elf.open('rb') as file:
        image = ELFFile(file)
        code = image.get_section_by_name('.text')
        return image.header.e_entry, code.header.sh_addr, code.data()


def expected(data, bin2):
    if not bin2:
        return b''.join(data[i : i + 640 : 2] for i in range(0, len(data), 1280))
    return bytes(
        (data[i] + data[i + 1] + data[i + 640] + data[i + 641] + 2) // 4
        for row in range(0, len(data), 1280)
        for i in range(row, row + 640, 2)
    )


def main():
    with tempfile.TemporaryDirectory() as temp:
        entry, address, code = compile_reducer(Path(temp))
    arm = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    arm.mem_map(address, 0x10000)
    arm.mem_write(address, code)
    arm.mem_map(SRC, 0x4C000, UC_PROT_READ)
    arm.mem_map(DST, 0x14000)
    arm.mem_map(STACK, 0x10000)
    rng = random.Random(0x3336)
    cases = 0
    guard = b'\xa5' * 16
    for image in [bytes(307200), b'\xff' * 307200, bytes(range(256)) * 1200, rng.randbytes(307200)]:
        for bin2 in (False, True):
            result = expected(image, bin2)
            for offset in (0, 1, 4):
                arm.mem_write(SRC + offset, image)
                arm.mem_write(DST, guard + bytes(76800) + guard)
                for reg, value in (
                    (UC_ARM_REG_R0, SRC + offset),
                    (UC_ARM_REG_R1, DST + 16),
                    (UC_ARM_REG_R2, int(bin2)),
                    (UC_ARM_REG_LR, END | 1),
                    (UC_ARM_REG_SP, STACK + 0x10000),
                ):
                    arm.reg_write(reg, value)
                arm.emu_start(entry, END, timeout=5000000, count=6000000)
                if (
                    arm.reg_read(UC_ARM_REG_PC) != END
                    or arm.mem_read(DST, 76832) != guard + result + guard
                ):
                    raise AssertionError((cases, offset, bin2))
                cases += 1
    print('PASS', cases, 'Thumb reductions,', cases * 76800, 'pixels and destination guards')


if __name__ == '__main__':
    main()
