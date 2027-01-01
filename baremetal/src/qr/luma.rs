// SPDX-License-Identifier: MIT
//! CPU-only preparation of packed luma. Never modify the borrowed ISP output.
pub(super) const WIDTH: usize = 640;
pub(super) const HEIGHT: usize = 480;
pub(super) const FULL: usize = WIDTH * HEIGHT;
pub(super) const HALF: usize = FULL / 4;
pub(super) const ROWS: usize = WIDTH * 2;

#[repr(C)]
#[derive(Clone, Copy, Default, Debug, Eq, PartialEq)]
pub(super) struct Window {
    pub x: u32,
    pub y: u32,
    pub width: u32,
    pub height: u32,
    pub inverted: u32,
}

pub(super) const REDUCED_FRAME: Window = Window {
    x: 0,
    y: 0,
    width: WIDTH as u32 / 2,
    height: HEIGHT as u32 / 2,
    inverted: 0,
};

impl Window {
    // Coordinates are in the output plane. Align source rows for 64-bit
    // loads and keep the reducer's output a whole number of four-pixel groups.
    pub(super) fn reduced_len(self) -> Option<usize> {
        let Window {
            x,
            y,
            width,
            height,
            inverted,
        } = self;
        (x < REDUCED_FRAME.width
            && y < REDUCED_FRAME.height
            && width >= 40
            && height >= 40
            && width <= REDUCED_FRAME.width - x
            && height <= REDUCED_FRAME.height - y
            && (x | width) & 7 == 0
            && inverted == 0)
            .then(|| (width * height) as usize)
    }
}

// Both buffers are normal memory. ISP DMA has completed, and the camera
// cannot overwrite this plane until the next preview request. One burst
// replaces eight independent uncached reads. Keep the tail in Rust.
#[cfg(target_arch = "arm")]
core::arch::global_asm!(
    ".section .text.bm_luma_blocks, \"ax\", %progbits",
    ".arm",
    ".balign 4",
    ".global bm_luma_blocks",
    ".type bm_luma_blocks, %function",
    "bm_luma_blocks:",
    "push {{r4-r6, r8-r10}}",
    "1:",
    "ldmia r0!, {{r3-r6, r8-r10, r12}}",
    "stmia r1!, {{r3-r6, r8-r10, r12}}",
    "subs r2, r2, #1",
    "bne 1b",
    "pop {{r4-r6, r8-r10}}",
    "bx lr",
    ".size bm_luma_blocks, . - bm_luma_blocks",
    ".previous",
);

pub(crate) fn copy_row(src: &[u8], dst: &mut [u8]) {
    assert_eq!(src.len(), dst.len());
    #[cfg(target_arch = "arm")]
    if src.len() >= 32 && (src.as_ptr() as usize | dst.as_ptr() as usize) & 7 == 0 {
        extern "C" {
            fn bm_luma_blocks(src: *const u8, dst: *mut u8, blocks: usize);
        }
        let blocks = src.len() / 32;
        // The slices cannot overlap, both are aligned, blocks > 0 and
        // the final whole block is entirely inside both slices.
        unsafe { bm_luma_blocks(src.as_ptr(), dst.as_mut_ptr(), blocks) };
        dst[blocks * 32..].copy_from_slice(&src[blocks * 32..]);
        return;
    }
    dst.copy_from_slice(src);
}

pub(super) fn crop(image: &[u8], dst: &mut [u8], win: Window) -> bool {
    let (x, y, w, h) = (
        win.x as usize,
        win.y as usize,
        win.width as usize,
        win.height as usize,
    );
    if x >= WIDTH
        || y >= HEIGHT
        || w < 40
        || h < 40
        || w > WIDTH - x
        || h > HEIGHT - y
        || (x | w | image.as_ptr() as usize | dst.as_ptr() as usize) & 7 != 0
        || image.len() != FULL
        || dst.len() < w * h
    {
        return false;
    }
    for (row, out) in dst[..w * h].chunks_exact_mut(w).enumerate() {
        let offset = (y + row) * WIDTH + x;
        copy_row(&image[offset..offset + w], out);
        if win.inverted != 0 {
            for word in out.chunks_exact_mut(8) {
                let value = u64::from_ne_bytes((&*word).try_into().unwrap());
                word.copy_from_slice(&(!value).to_ne_bytes());
            }
        }
    }
    true
}

// Four independent 16-bit lanes. Each holds at most 4*255 + 2.
#[inline(always)]
fn reduce_four(top: u64, bottom: Option<u64>) -> u32 {
    const MASK: u64 = 0x00ff_00ff_00ff_00ff;
    let lanes = if let Some(b) = bottom {
        let sum = (top & MASK)
            + ((top >> 8) & MASK)
            + (b & MASK)
            + ((b >> 8) & MASK)
            + 0x0002_0002_0002_0002;
        (sum >> 2) & MASK
    } else {
        top & MASK
    };
    let pairs = (lanes | (lanes >> 8)) & 0x0000_ffff_0000_ffff;
    (pairs | (pairs >> 16)) as u32
}

pub(super) fn reduce(image: &[u8], dst: &mut [u8], bin: bool, buffered: bool, area: Window) {
    assert_eq!(image.len(), FULL);
    let (plane, scratch) = dst.split_at_mut(area.reduced_len().unwrap());
    let x = area.x as usize * 2;
    let w = area.width as usize;
    let buffered = buffered && (image.as_ptr() as usize | scratch.as_ptr() as usize) & 7 == 0;
    for (source, out) in image[area.y as usize * ROWS..]
        .chunks_exact(ROWS)
        .zip(plane.chunks_exact_mut(w))
    {
        let source = &source[x..];
        let row = if buffered {
            if bin && w == WIDTH / 2 {
                copy_row(source, &mut scratch[..ROWS]);
            } else {
                copy_row(&source[..2 * w], &mut scratch[..2 * w]);
                if bin {
                    copy_row(
                        &source[WIDTH..WIDTH + 2 * w],
                        &mut scratch[WIDTH..WIDTH + 2 * w],
                    );
                }
            }
            &scratch[..]
        } else {
            source
        };
        // When the input is unaligned, use ordinary byte loads. In the
        // live path the rows and output are always aligned.
        if row.as_ptr() as usize & 7 != 0 {
            for (x, pixel) in out.iter_mut().enumerate() {
                let p = 2 * x;
                *pixel = if bin {
                    ((row[p] as u16
                        + row[p + 1] as u16
                        + row[p + WIDTH] as u16
                        + row[p + WIDTH + 1] as u16
                        + 2)
                        / 4) as u8
                } else {
                    row[p]
                };
            }
            continue;
        }
        for (x, dest) in out.chunks_exact_mut(4).enumerate() {
            // x indexes a complete group of 8 source bytes inside the
            // checked column interval. The second row keeps a 640-byte stride.
            let words = row.as_ptr().cast::<u64>();
            let top = unsafe { words.add(x).read() }.to_le();
            let bottom = bin.then(|| unsafe { words.add(x + WIDTH / 8).read() }.to_le());
            dest.copy_from_slice(&reduce_four(top, bottom).to_le_bytes());
        }
    }
}

// Separable [1, 2, 1] in both directions, rounded once. Use the binned
// source at the one-pixel border. The largest weighted sum is 4080.
pub(super) fn smooth(input: &[u8], out: &mut [u8], w: usize) {
    assert!(w >= 40 && input.len() >= 3 * w && input.len().is_multiple_of(w));
    out.copy_from_slice(input);
    // Reuse two adjacent vertical sums for each new output pixel.
    for y in 1..input.len() / w - 1 {
        let line = &input[(y - 1) * w..][..3 * w];
        let dst = &mut out[y * w..][..w];
        let (a, rest) = line.split_at(w);
        let (b, c) = rest.split_at(w);
        let vertical = |i: usize| u16::from(a[i]) + 2 * u16::from(b[i]) + u16::from(c[i]);
        let mut left = vertical(0);
        let mut middle = vertical(1);
        for i in 2..w {
            let right = vertical(i);
            dst[i - 1] = ((left + 2 * middle + right + 8) >> 4) as u8;
            left = middle;
            middle = right;
        }
    }
}

// Compare a pixel to the mean of a clipped local square. A 21-row
// column holds at most 5355. Keep the output and columns in wiped scratch.
pub(super) fn threshold(input: &[u8], dst: &mut [u8], w: usize, r: usize, bias: i8) {
    assert!((40..=WIDTH / 2).contains(&w) && input.len().is_multiple_of(w));
    let h = input.len() / w;
    assert!((40..=HEIGHT / 2).contains(&h) && (1..=10).contains(&r));
    let (out, tmp) = dst.split_at_mut(input.len());
    assert!(tmp.len() >= w * 2 && tmp.as_ptr().cast::<u16>().is_aligned());
    // Both slices are disjoint, the w u16 words are initialized and
    // aligned, and their temporary borrow ends before the next decode.
    let columns = unsafe { core::slice::from_raw_parts_mut(tmp.as_mut_ptr().cast::<u16>(), w) };
    columns.fill(0);
    let add = |columns: &mut [u16], line: usize| {
        for (col, &value) in columns.iter_mut().zip(&input[line * w..][..w]) {
            *col += value as u16;
        }
    };
    for line in 0..r {
        add(columns, line);
    }
    for y in 0..h {
        if y > r && y + r < h {
            let entering = &input[(y + r) * w..][..w];
            let leaving = &input[(y - r - 1) * w..][..w];
            for ((col, &a), &b) in columns.iter_mut().zip(entering).zip(leaving) {
                *col = *col - u16::from(b) + u16::from(a);
            }
        } else if y + r < h {
            add(columns, y + r);
        } else if y > r {
            for (col, &value) in columns.iter_mut().zip(&input[(y - r - 1) * w..][..w]) {
                *col -= value as u16;
            }
        }
        let height = ((y + r + 1).min(h) - y.saturating_sub(r)) as u32;
        let src = &input[y * w..][..w];
        let dst = &mut out[y * w..][..w];
        // Only the two edges need a varying area. Across the interior
        // slide a complete window by subtracting and adding one column.
        let span = 2 * r + 1;
        let pixel = |x: usize, width: usize, sum: i32| {
            let area = height as i32 * width as i32;
            if (i32::from(src[x]) + i32::from(bias)) * area < sum {
                0
            } else {
                255
            }
        };
        let mut sum: i32 = columns[..r].iter().map(|&v| i32::from(v)).sum();
        for x in 0..=r {
            sum += i32::from(columns[x + r]);
            dst[x] = pixel(x, x + r + 1, sum);
        }
        for (i, (&a, &b)) in columns[span..].iter().zip(&*columns).enumerate() {
            sum += i32::from(a) - i32::from(b);
            let x = i + r + 1;
            dst[x] = pixel(x, span, sum);
        }
        for x in w - r..w {
            sum -= i32::from(columns[x - r - 1]);
            dst[x] = pixel(x, w - x + r, sum);
        }
    }
}
