// SPDX-License-Identifier: MIT
//! Integer limited-range BT.601 NV12 → big-endian RGB565 for app preview.
//! Downsample 640x480 by two, cropping the sides only on square panels.
pub const FRAME_BYTES: usize = 640 * 480 * 3 / 2;
pub fn pixel(y: u8, u: u8, v: u8) -> u16 {
    let c = y as i32 - 16;
    let d = u as i32 - 128;
    let e = v as i32 - 128;
    let r = ((298 * c + 409 * e + 128) >> 8).clamp(0, 255) as u16;
    let g = ((298 * c - 100 * d - 208 * e + 128) >> 8).clamp(0, 255) as u16;
    let b = ((298 * c + 516 * d + 128) >> 8).clamp(0, 255) as u16;
    ((r & 0xf8) << 8) | ((g & 0xfc) << 3) | (b >> 3)
}
pub fn center_crop_row(frame: &[u8], row: usize, out: &mut [u8]) -> Result<(), &'static str> {
    if frame.len() != FRAME_BYTES || row >= 240 || !matches!(out.len(), 480 | 640) {
        return Err("nv12-frame-contract");
    }
    let left = (640 - out.len()) / 2;
    // The sensor planes live in uncached memory. Fetch four output
    // pixels per aligned pair of Y/UV loads. Sliced buffers may be unaligned.
    if frame.as_ptr() as usize % 8 == 0 {
        let y = row * 1280 + left;
        let uv = 640 * 480 + row * 640 + left;
        for (i, pair) in out.chunks_exact_mut(8).enumerate() {
            // Both strides and the crop offset are multiples of eight.
            // Frame length and row checks above cover both full slices.
            let (luma, chroma) = unsafe {
                let ptr = frame.as_ptr().add(i * 8);
                (
                    ptr.add(y).cast::<u64>().read().to_le(),
                    ptr.add(uv).cast::<u64>().read().to_le(),
                )
            };
            for j in 0..4 {
                let shift = j * 16;
                let rgb = pixel(
                    (luma >> shift) as u8,
                    (chroma >> shift) as u8,
                    (chroma >> (shift + 8)) as u8,
                );
                pair[j * 2..j * 2 + 2].copy_from_slice(&rgb.to_be_bytes());
            }
        }
        return Ok(());
    }
    for x in 0..out.len() / 2 {
        let source_x = left + x * 2;
        let y = frame[row * 2 * 640 + source_x];
        let uv = 640 * 480 + row * 640 + source_x;
        out[x * 2..x * 2 + 2].copy_from_slice(&pixel(y, frame[uv], frame[uv + 1]).to_be_bytes());
    }
    Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn word_reads_match_unaligned_reference() {
        let mut data = vec![0u64; FRAME_BYTES / 8];
        let bytes =
            unsafe { core::slice::from_raw_parts_mut(data.as_mut_ptr().cast::<u8>(), FRAME_BYTES) };
        for (i, byte) in bytes.iter_mut().enumerate() {
            *byte = (i * 73 + i / 233) as u8;
        }
        let mut shifted = vec![0];
        shifted.extend_from_slice(bytes);
        for width in [480, 640] {
            let mut a = vec![0; width];
            let mut b = vec![0; width];
            for y in 0..240 {
                center_crop_row(bytes, y, &mut a).unwrap();
                center_crop_row(&shifted[1..], y, &mut b).unwrap();
                assert_eq!(a, b);
            }
        }
    }
    #[test]
    fn broadcast_color_vectors_and_saturation() {
        assert_eq!(pixel(16, 128, 128), 0);
        assert_eq!(pixel(235, 128, 128), 0xffff);
        assert_eq!(pixel(81, 90, 240), 0xf800);
        assert_eq!(pixel(145, 54, 34), 0x07e0);
        assert_eq!(pixel(41, 240, 110), 0x001f);
        assert_eq!(pixel(0, 128, 128), 0);
        assert_eq!(pixel(255, 128, 128), 0xffff);
    }
    #[test]
    fn landscape_includes_outer_columns_and_last_chroma_pair() {
        let mut frame = vec![128; FRAME_BYTES];
        frame[..640 * 480].fill(16);
        frame[478 * 640] = 235;
        frame[478 * 640 + 638] = 81;
        frame[FRAME_BYTES - 2..].copy_from_slice(&[90, 240]);
        let mut out = [0; 640];
        center_crop_row(&frame, 239, &mut out).unwrap();
        assert_eq!(&out[..4], &[255, 255, 0, 0]);
        assert_eq!(&out[636..], &[0, 0, 248, 0]);
        assert!(center_crop_row(&frame, 239, &mut out[..639]).is_err());
    }
    #[test]
    fn crop_stride_chroma_and_big_endian_match_camera_contract() {
        let mut frame = vec![128; FRAME_BYTES];
        frame[..640 * 480].fill(16);
        frame[0] = 235;
        frame[80] = 235;
        frame[558] = 235;
        frame[478 * 640 + 80] = 235;
        let mut out = [0; 480];
        center_crop_row(&frame, 0, &mut out).unwrap();
        assert_eq!(&out[..4], &[255, 255, 0, 0]);
        assert_eq!(&out[478..], &[255, 255]);
        center_crop_row(&frame, 239, &mut out).unwrap();
        assert_eq!(&out[..2], &[255, 255]);
        assert!(center_crop_row(&frame, 240, &mut out).is_err());
        assert!(center_crop_row(&frame[..FRAME_BYTES - 1], 0, &mut out).is_err());
    }
}
