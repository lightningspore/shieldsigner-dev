// SPDX-License-Identifier: MIT
#[path = "../src/rgb565.rs"]
mod rgb565;

// Same NV12 crop and pixel conversion as the Pico, in LVGL byte order.
#[no_mangle]
pub unsafe extern "C" fn bm_ui_scan_convert(
    frame: *const u8, len: usize, out: *mut u8, capacity: usize,
) -> i32 {
    if frame.is_null() || out.is_null() || len != rgb565::FRAME_BYTES || capacity != 320*240*2 {
        return -1;
    }
    let src = std::slice::from_raw_parts(frame, len);
    let dst = std::slice::from_raw_parts_mut(out, capacity);
    rgb565::lvgl_frame(src, dst, |s, d| d.copy_from_slice(s)).map_or(-1, |_| 0)
}
