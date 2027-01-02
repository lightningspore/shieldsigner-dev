// SPDX-License-Identifier: MIT
//! Single foreground owner; IRQs never access or allocate this state.
extern crate alloc;

use alloc::boxed::Box;
use core::sync::atomic::{AtomicBool, Ordering};
static ACTIVE: AtomicBool = AtomicBool::new(false);
static mut SESSION: Option<Box<super::isp_3a::Feedback>> = None;
static mut LAST_QR_HIT: Option<u64> = None;
static mut FIRST: bool = false;
pub fn active() -> bool {
    ACTIVE.load(Ordering::Acquire)
}
pub fn prepare(address: usize, frame_us: u64, options: super::camera::CaptureOptions) {
    if let Ok(mut state) = super::isp_3a::Feedback::new(address, frame_us, options) {
        if state.consume().is_ok() {
            state.publish_controls();
            unsafe {
                SESSION = Some(Box::new(state));
                FIRST = true;
            }
        }
    }
}
fn start(options: super::camera::CaptureOptions) -> i32 {
    if ACTIVE.swap(true, Ordering::AcqRel) {
        return -1;
    }
    super::camera_timing::begin();
    super::runtime::board::quiet(|| super::camera::run_with(options));
    if unsafe { (&*core::ptr::addr_of!(SESSION)).is_none() } {
        stop();
        return -1;
    }
    super::camera_timing::capture_complete();
    0
}

#[cfg(feature = "full-pico-lcd")]
#[no_mangle]
pub extern "C" fn bm_camera_preview_start(
    color: u32, enable_color: u32, lines: u32, gain: u32, bayer_iso: u32, focus_meter: u32,
) -> i32 {
    let [brightness, contrast, saturation, hue] = color.to_le_bytes();
    let bayer_nr = super::isp_bayer::Profile::from_iso(bayer_iso);
    if bayer_iso != 0 && bayer_nr.is_none() { return -1; }
    start(super::camera::CaptureOptions {
        prepared: None,
        focus_meter: focus_meter != 0,
        bayer_nr,
        preview_color: (enable_color != 0).then_some(shieldsigner_rkaiq::isp_color::ColorProcessing {
            enabled: true, brightness, contrast, saturation, hue,
        }),
        manual: (lines != 0).then_some(shieldsigner_rkaiq::exposure::Codes {
            integration_time: lines,
            gain,
        }),
    })
}

#[cfg(feature = "full-pico-lcd")]
#[no_mangle]
pub extern "C" fn bm_camera_meter(field: u32) -> i32 {
    unsafe {
        (&*core::ptr::addr_of!(SESSION))
            .as_ref()
            .map_or(-1, |state| state.meter_field(field))
    }
}

#[no_mangle]
pub extern "C" fn bm_camera_preview(op: u32) -> i32 {
    match op {
        0 => start(Default::default()),
        1 => {
            if !active() {
                return -1;
            }
            let result: Result<(), &'static str> = super::runtime::board::quiet(|| unsafe {
                let state = (&mut *core::ptr::addr_of_mut!(SESSION))
                    .as_mut()
                    .ok_or("preview-state")?;
                if FIRST {
                    FIRST = false;
                } else {
                    state.advance(true)?;
                    state.consume()?;
                    state.publish_controls();
                }
                // Only the two RAW slots are active while the app borrows NV12.
                // ISP output is not rewritten until the next preview request.
                #[cfg(feature="full-pico-lcd")]
                state.arm_preview(LAST_QR_HIT.is_some_and(|hit| {
                    super::cpu::counter().wrapping_sub(hit) < 24 * 200_000
                }))?;
                Ok(())
            });
            if result.is_err() {
                let interrupted=super::runtime::take_interrupt();
                stop();
                if interrupted {-2}else{-1}
            } else {
                0
            }
        }
        2 => {
            stop();
            0
        }
        3 => active() as i32,
        4 => unsafe {
            (&*core::ptr::addr_of!(SESSION))
                .as_ref()
                .map_or(0, |s| s.index as i32 + 1)
        },
        // Foreground QR consumer only. Expire on a stall or teardown.
        #[cfg(feature="full-pico-lcd")]
        5 if active() => {
            unsafe { LAST_QR_HIT = Some(super::cpu::counter()); }
            0
        }
        // The foreground scanner requests this between attempts. As with a
        // failed exposure write, do not continue with uncertain sensor state.
        #[cfg(feature = "full-pico-lcd")]
        6 if active() => {
            let result = super::runtime::board::quiet(|| unsafe {
                (&mut *core::ptr::addr_of_mut!(SESSION))
                    .as_mut()
                    .ok_or("preview-state")?
                    .adjust_scan_timing()
            });
            match result {
                Ok(changed) => i32::from(changed),
                Err(_) => {
                    stop();
                    -1
                }
            }
        }
        _ => -1,
    }
}
fn stop() {
    super::runtime::board::quiet(|| {
        let _ = super::camera::stop_stream();
    });
    unsafe {
        LAST_QR_HIT = None;
        SESSION = None;
        FIRST = false;
    }
    ACTIVE.store(false, Ordering::Release);
}
