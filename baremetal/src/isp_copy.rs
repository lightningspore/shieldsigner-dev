// SPDX-License-Identifier: MIT
//! Copy completed, uncached ISP statistics and image rows to cached memory.

// Both buffers are normal memory. ISP DMA has completed, and the camera
// cannot overwrite this plane until the next preview request. One burst
// replaces eight independent uncached reads. Keep the tail in Rust.
#[cfg(target_arch = "arm")]
core::arch::global_asm!(
    ".section .text.bm_isp_blocks, \"ax\", %progbits",
    ".arm",
    ".balign 4",
    ".global bm_isp_blocks",
    ".type bm_isp_blocks, %function",
    "bm_isp_blocks:",
    "push {{r4-r6, r8-r10}}",
    "1:",
    "ldmia r0!, {{r3-r6, r8-r10, r12}}",
    "stmia r1!, {{r3-r6, r8-r10, r12}}",
    "subs r2, r2, #1",
    "bne 1b",
    "pop {{r4-r6, r8-r10}}",
    "bx lr",
    ".size bm_isp_blocks, . - bm_isp_blocks",
    ".previous",
);

pub(crate) fn copy_bytes(src: &[u8], dst: &mut [u8]) {
    assert_eq!(src.len(), dst.len());
    #[cfg(target_arch = "arm")]
    if src.len() >= 32 && (src.as_ptr() as usize | dst.as_ptr() as usize) & 7 == 0 {
        extern "C" {
            fn bm_isp_blocks(src: *const u8, dst: *mut u8, blocks: usize);
        }
        let blocks = src.len() / 32;
        // The slices cannot overlap, both are aligned, blocks > 0 and
        // the final whole block is entirely inside both slices.
        unsafe { bm_isp_blocks(src.as_ptr(), dst.as_mut_ptr(), blocks) };
        dst[blocks * 32..].copy_from_slice(&src[blocks * 32..]);
        return;
    }
    dst.copy_from_slice(src);
}
