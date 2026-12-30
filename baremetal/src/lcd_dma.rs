// SPDX-License-Identifier: MIT
//! Full Pico scan preview only. One foreground owner of PL330 channel 0.
//! SPI0 TX request 1, per the pinned RV1106 device tree. No DMA IRQs.
use core::arch::asm;
use core::ptr::{copy_nonoverlapping, read_volatile, write_volatile};
use core::sync::atomic::{AtomicBool, AtomicU32, Ordering::Relaxed};

const DMA: usize = 0xff420000;
const SPI: usize = 0xff500000;
// PERI_SGRF FIREWALL_CON2. SPI0 field measured on this full Pico.
// This RAM boot skips the SDK SPL. Only change the SPI0 bit and restore
// its incoming state before releasing the DMA frame.
const PERI: usize = 0xff070028;
const SPI0_BIT: u32 = 1 << 5;
static RESTORE: AtomicBool = AtomicBool::new(false);
// Normal noncacheable DDR in cpu.rs, after ISP statistics and before USB.
// Never point the controller at an LVGL, MicroPython or camera allocation.
const PIXELS: usize = 0x03b00000;
const CODE: usize = PIXELS + 0x30000;
const BYTES: usize = 320 * 240 * 2;
const _: () = assert!(PIXELS + BYTES <= CODE && CODE + 64 <= 0x03c00000);
static ACTIVE: AtomicBool = AtomicBool::new(false);
static START: AtomicU32 = AtomicU32::new(0);
static SENT: AtomicU32 = AtomicU32::new(0);
static DONE: AtomicU32 = AtomicU32::new(0);
static ERROR: AtomicU32 = AtomicU32::new(0);

fn read(addr: usize) -> u32 {
    unsafe { read_volatile(addr as *const u32) }
}
fn write(addr: usize, x: u32) {
    unsafe {
        write_volatile(addr as *mut u32, x);
    }
}
fn barrier() {
    unsafe {
        asm!("dsb sy", options(nostack));
    }
}
fn now() -> u32 {
    crate::cpu::counter() as u32
}

// DMAMOV SAR, DAR, CCR. Fixed destination, incrementing source, eight
// byte-wide beats per burst. FLUSHP precedes the first handshake.
// LP0 x75, LP1 x256, WFPB / LDB / STPB, LPEND1, LPEND0, WMB, END.
fn program(ns: bool) -> [u8; 64] {
    let mut code = [0; 64];
    let ccr = 1 | (7 << 4) | (7 << 18) | if ns { (1 << 9) | (1 << 23) } else { 0 };
    for (pos, reg, value) in [
        (0, 0, PIXELS as u32),
        (6, 2, (SPI + 0x400) as u32),
        (12, 1, ccr),
    ] {
        code[pos] = 0xbc;
        code[pos + 1] = reg;
        code[pos + 2..pos + 6].copy_from_slice(&value.to_le_bytes());
    }
    code[18..35].copy_from_slice(&[
        0x35, 8, 0x20, 74, 0x22, 255, 0x32, 8, 0x07, 0x2b, 8, 0x3c, 5, 0x38, 9, 0x13, 0,
    ]);
    code
}

fn idle_spi() {
    write(SPI + 0x3c, 0);
    write(SPI + 0x0c, 0);
    write(SPI + 8, 0);
    barrier();
}

fn finish() {
    idle_spi();
    if RESTORE.swap(false, Relaxed) {
        write(PERI, (SPI0_BIT << 16) | SPI0_BIT);
        barrier();
        if read(PERI) & SPI0_BIT == 0 {
            crate::reset();
        }
    }
    // Release and erase the private preview copy only after the bus is idle.
    for i in 0..BYTES / 4 {
        unsafe {
            write_volatile((PIXELS as *mut u32).add(i), 0);
        }
    }
    barrier();
    ACTIVE.store(false, Relaxed);
}

fn abort(reason: u32) {
    ERROR.store(reason, Relaxed);
    // Dedicated controller: no other channel or manager program is allowed
    // at launch. Reset a wedged transfer before releasing its source.
    write(SPI + 0x3c, 0);
    write(0xff3b2a14, 0x01000100);
    barrier();
    let t = now();
    while now().wrapping_sub(t) < 240 {}
    write(0xff3b2a14, 0x01000000);
    barrier();
    finish();
}

pub fn busy() -> bool {
    if !ACTIVE.load(Relaxed) {
        return false;
    }
    if read(DMA + 0x30) & 1 != 0 || read(DMA + 0x34) & 1 != 0 {
        abort(0x100 | read(DMA + 0x40));
    } else if read(SPI + 0x34) & 0xe != 0 {
        abort(2);
    } else if read(DMA + 0x100) & 15 == 0
        && read(DMA + 0x400) == (PIXELS + BYTES) as u32
        && read(SPI + 0x1c) == 0
        && read(SPI + 0x24) & 1 == 0
    {
        finish();
        DONE.fetch_add(1, Relaxed);
    } else if now().wrapping_sub(START.load(Relaxed)) > 24 * 400_000 {
        abort(3);
    }
    ACTIVE.load(Relaxed)
}

pub fn drain() {
    while busy() {
        crate::usb::poll();
    }
}

pub fn available() -> bool {
    ERROR.load(Relaxed) == 0
}

pub fn submit(data: &[u8], divisor: u32) -> bool {
    if data.len() != BYTES || !available() || busy() {
        return false;
    }
    // CRU PERICLKGATE_CON5 bit 8, ACLK_DMAC.
    write(0xff3b2814, 0x01000000);
    barrier();
    let config = read(DMA + 0xe00);
    if config & 1 == 0
        || (config >> 12) & 31 == 0
        || read(DMA + 0xd00) & 1 != 0
        || read(DMA) & 15 != 0
        || read(DMA + 0x20) != 0
        || (0..=((config >> 4) & 7)).any(|n| read(DMA + 0x100 + 8 * n as usize) & 15 != 0)
    {
        ERROR.store(1, Relaxed);
        return false;
    }
    let ns = config & 4 != 0;
    if ns && read(PERI) & SPI0_BIT != 0 {
        write(PERI, SPI0_BIT << 16);
        barrier();
        if read(PERI) & SPI0_BIT != 0 {
            ERROR.store(5, Relaxed);
            return false;
        }
        RESTORE.store(true, Relaxed);
    }
    let code = program(ns);
    unsafe {
        copy_nonoverlapping(data.as_ptr(), PIXELS as *mut u8, BYTES);
        copy_nonoverlapping(code.as_ptr(), CODE as *mut u8, code.len());
    }
    barrier();
    write(SPI + 8, 0);
    write(SPI + 0x38, 1);
    write(SPI, 1 | (1 << 13) | (1 << 11) | (1 << 10) | (1 << 18));
    // TX-only mode is FIFO paced. CTRLR1 counts received frames only.
    write(SPI + 0x10, divisor);
    write(SPI + 0x40, 15);
    write(SPI + 0x3c, 2);
    write(SPI + 0x0c, 1);
    write(SPI + 8, 1);
    START.store(now(), Relaxed);
    ACTIVE.store(true, Relaxed);
    write(DMA + 0xd08, if ns { 0xa2 << 16 } else { 0xa0 << 16 });
    write(DMA + 0xd0c, CODE as u32);
    barrier();
    write(DMA + 0xd04, 0);
    barrier();
    // Wait for this launch to leave STOPPED, so a previous final SAR
    // cannot be mistaken for completion of a newly submitted frame.
    while read(DMA + 0x100) & 15 == 0 {
        if now().wrapping_sub(START.load(Relaxed)) > 24 * 2000 {
            abort(4);
            return false;
        }
    }
    SENT.fetch_add(1, Relaxed);
    true
}

pub fn stat(i: u32) -> u32 {
    match i {
        0 => busy() as u32,
        1 => SENT.load(Relaxed),
        2 => DONE.load(Relaxed),
        3 => ERROR.load(Relaxed),
        5 => RESTORE.load(Relaxed) as u32,
        4 if ACTIVE.load(Relaxed) => read(DMA + 0x400)
            .wrapping_sub(PIXELS as u32)
            .min(BYTES as u32),
        _ => 0,
    }
}
