// SPDX-License-Identifier: MIT
#[path = "../../src/hash_runtime.rs"]
mod hash_runtime;
#[path = "../../src/isp_copy.rs"]
mod isp_copy;
#[path = "../preview.rs"]
mod preview;
#[path = "../../src/qr/mod.rs"]
mod qr;
#[path = "../../src/unicode_runtime.rs"]
mod unicode_runtime;

// The browser terminates the worker on reset. There is no USB console.
mod usb {
    pub fn poll() {}
}
mod runtime {
    pub fn interrupt_pending() -> bool { false }
    pub fn take_interrupt() {}
}
