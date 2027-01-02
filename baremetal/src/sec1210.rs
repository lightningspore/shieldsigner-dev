// SPDX-License-Identifier: MIT
//! Full-size carrier SC1 activation, dual-slot status and fixed read-only T=1 commands.
//! Serial envelope follows CCID 1.7.1 ccid_serial.c, SEC1210UR2.
mod command;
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
    let mut buf = [0; command::MAX_TX];
    let Some(tx) = command::encode(op, seq, &mut buf) else {
        return -1;
    };
    let fast_response = matches!(op, 0x300..=0x302 | 0x310..=0x315 | 0x400..=0x52b | 0x601..=0x63b);
    if !init() {
        return -2;
    }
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
        if (n != 0 && expired(last, if fast_response { 3 } else { 100 })) || expired(start, 1800) {
            return n as i32;
        }
    }
}
