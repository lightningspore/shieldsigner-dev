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
    for (y, row) in dst.chunks_exact_mut(640).enumerate() {
        if rgb565::center_crop_row(src, y, row).is_err() { return -1; }
        for pair in row.chunks_exact_mut(2) { pair.swap(0, 1); }
    }
    0
}
