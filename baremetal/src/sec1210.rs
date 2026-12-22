// SPDX-License-Identifier: MIT
//! Full-size carrier SC1 activation, dual-slot status. Fixed T=1 diagnostic and read-only GlobalPlatform metadata. No storage operations.
//! Serial envelope follows CCID 1.7.1 ccid_serial.c, SEC1210UR2.
use core::ptr::{read_volatile, write_volatile};
const BASE: usize = super::UART;
fn read(off: usize) -> u32 {
    unsafe { read_volatile((BASE + off) as *const u32) }
}
fn write(off: usize, v: u32) {
    unsafe { write_volatile((BASE + off) as *mut u32, v) }
}
fn expired(start: u64, ms: u64) -> bool {
    crate::usb::poll();
    crate::cpu::counter().wrapping_sub(start) > 24000 * ms
}
fn init() -> bool {
    // rv1106 clk_uart2 mux CLKSEL_CON11 selects xin24m. UART2 is already
    // clocked by DDR loader. UART interrupts and debug output remain disabled.
    write(4, 0);
    write(8, 7);
    let start = crate::cpu::counter();
    while read(0x7c) & 1 != 0 {
        if expired(start, 20) {
            return false;
        }
    }
    unsafe {
        write_volatile(0xff3b032c as *mut u32, 0x00030002);
    }
    write(0xc, 0x87);
    if read(0xc) & 128 == 0 {
        return false;
    }
    write(0, 13); // 24 MHz / (16 * 13) = 115384.6 baud
    write(4, 0);
    let valid = read(0) == 13 && read(4) == 0;
    write(0xc, 7);
    write(8, 7);
    if !valid || read(0xc) != 7 {
        return false;
    }
    // UART2 M1 TX GPIO1_B2 and RX GPIO1_B3, function 2.
    unsafe {
        write_volatile(0xff538008 as *mut u32, 0xff002200);
    }
    true
}
#[no_mangle]
pub unsafe extern "C" fn bm_reader(op: u32, seq: u32, out: *mut u8) -> i32 {
    // Bench profile for the observed JCOP3 ATR only. The bridge handles PPS.
    let mut row = [0u8; 9];
    let gallery = matches!(op, 0x300 | 0x301 | 0x302 | 0x400..=0x52b);
    let (op, slot, param, body): (u8, u8, u8, &[u8]) = match op {
        0x165 => (0x65, 1, 0, &[]),
        0x65 | 0x63 => (op as u8, 0, 0, &[]),
        0x62 => (0x62, 0, 2, &[]), // explicit Class B (3 V)
        0x161 => (0x61, 0, 1, &[0x18, 0x10, 0xff, 0x4d, 0, 0xfe, 0]),
        // T=1 I-block, N(S)=0, empty SELECT by name, LRC.
        0x16f => (0x6f, 0, 0, &[0, 0, 5, 0, 0xa4, 4, 0, 0, 0xa5]),
        // SELECT Pocket Dungeon by exact AID after reset.
        0x201 => (
            0x6f,
            0,
            0,
            &[
                0x0, 0x0, 0xd, 0x0, 0xa4, 0x4, 0x0, 0x7, 0xf0, 0x53, 0x53, 0x44, 0x47, 0x1, 0x1,
                0x0, 0x59,
            ],
        ),
        // Standard and legacy Type 4 NDEF application SELECTs in sequence.
        0x202 => (
            0x6f,
            0,
            0,
            &[
                0x0, 0x0, 0xd, 0x0, 0xa4, 0x4, 0x0, 0x7, 0xd2, 0x76, 0x0, 0x0, 0x85, 0x1, 0x1, 0x0,
                0x8b,
            ],
        ),
        0x203 => (
            0x6f,
            0,
            0,
            &[
                0x0, 0x40, 0xc, 0x0, 0xa4, 0x4, 0xc, 0x7, 0xd2, 0x76, 0x0, 0x0, 0x85, 0x1, 0x0,
                0xc7,
            ],
        ),
        // Read checkpoint immediately after applet SELECT.
        0x204 => (0x6f, 0, 0, &[0, 0x40, 5, 0x80, 0x10, 0, 0, 3, 0xd6]),
        // T=1 IFSD 96, SELECT image AID and read 121 fixed 80-byte blocks.
        0x300 => (0x6f, 0, 0, &[0, 0xc1, 1, 96, 0xa0]),
        0x301 => (
            0x6f,
            0,
            0,
            &[
                0, 0, 13, 0, 0xa4, 4, 0, 7, 0xf0, 0x53, 0x53, 0x49, 0x4d, 1, 1, 0, 0x5e,
            ],
        ),
        // SELECT movie applet. Read offsets are bounded to 300 blocks.
        0x302 => (
            0x6f,
            0,
            0,
            &[
                0, 0, 13, 0, 0xa4, 4, 0, 7, 0xf0, 0x53, 0x53, 0x4d, 0x56, 1, 1, 0, 0x41,
            ],
        ),
        0x400..=0x52b => {
            let offset = ((op - 0x400) * 80) as u16;
            let pcb = if op & 1 == 0 { 0x40 } else { 0 };
            row[..8].copy_from_slice(&[
                0,
                pcb,
                5,
                0x80,
                0x30,
                (offset >> 8) as u8,
                offset as u8,
                80,
            ]);
            row[8] = row[..8].iter().fold(0, |a, x| a ^ x);
            (0x6f, 0, 0, &row)
        }
        // GET DATA for key descriptors and card recognition. No key material.
        0x1e0 => (
            0x6f,
            0,
            0,
            &[0x0, 0x40, 0x5, 0x80, 0xca, 0x0, 0xe0, 0x0, 0xef],
        ),
        0x166 => (
            0x6f,
            0,
            0,
            &[0x0, 0x0, 0x5, 0x80, 0xca, 0x0, 0x66, 0x0, 0x29],
        ),
        // R-blocks acknowledging chained card replies, N(R)=0 or 1.
        0x180 => (0x6f, 0, 0, &[0, 0x80, 0, 0x80]),
        0x190 => (0x6f, 0, 0, &[0, 0x90, 0, 0x90]),
        _ => return -1,
    };
    if seq > 255 {
        return -1;
    }
    if !init() {
        return -2;
    }
    let mut buf = [0u8; 30];
    let tx = &mut buf[..13 + body.len()];
    tx[..12].copy_from_slice(&[
        3,
        6,
        op,
        body.len() as u8,
        0,
        0,
        0,
        slot,
        seq as u8,
        param,
        0,
        0,
    ]);
    let end = tx.len() - 1;
    tx[12..end].copy_from_slice(body);
    tx[end] = tx[..end].iter().fold(0, |a, b| a ^ b);
    let start = crate::cpu::counter();
    for &byte in tx.iter() {
        while read(0x7c) & 2 == 0 {
            if expired(start, 50) {
                return -3;
            }
        }
        write(0, byte as u32);
    }
    let mut n = 0;
    let mut last = start;
    loop {
        let lsr = read(0x14);
        if lsr & 0x1e != 0 {
            return -4;
        }
        if lsr & 1 != 0 {
            *out.add(n) = read(0) as u8;
            n += 1;
            last = crate::cpu::counter();
            if n == 128 {
                return -5;
            }
        }
        if (n != 0 && expired(last, if gallery { 3 } else { 100 })) || expired(start, 1800) {
            return n as i32;
        }
    }
}
