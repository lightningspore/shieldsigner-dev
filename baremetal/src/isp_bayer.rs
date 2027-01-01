// SPDX-License-Identifier: MIT
//! Session-only spatial Bayer noise reduction for the fixed SC3336 mode.
//! Profiles are generated and checked against the captured register trace.
#[cfg(not(test))]
include!(concat!(env!("OUT_DIR"), "/baynr.rs"));

pub const BASE: usize = 0x3a00;
#[derive(Clone, Copy)]
pub struct Profile(usize);

impl Profile {
    pub fn from_iso(iso: u32) -> Option<Self> {
        let gain = iso / 50;
        if iso % 50 != 0 || !gain.is_power_of_two() {
            return None;
        }
        let i = gain.trailing_zeros() as usize;
        (i < TABLE.len()).then_some(Self(i))
    }

    pub fn iso(self) -> u32 {
        50 << self.0
    }

    // The first control write leaves BAYNR disabled until the captured
    // enable at the end. Preserve that sequencing and all other registers.
    pub fn substitute(self, offset: usize, literal: u32) -> u32 {
        if !(BASE..=BASE + 0x94).contains(&offset) {
            return literal;
        }
        let value = TABLE[self.0][(offset - BASE) / 4];
        if offset == BASE {
            (value & !1) | (literal & 1)
        } else {
            value
        }
    }

    pub fn matches(self, mut read: impl FnMut(usize) -> u32) -> bool {
        // After frame 1 on RV1103, CTRL reads back with bit 31 set.
        // At every calibrated ISO the last six gain words (0x3a80..94)
        // read as zero. Keep the SDK writes, but verify only 0x3a00..7c.
        let words = &TABLE[self.0];
        read(BASE) & !(1 << 31) == words[0] && (1..32).all(|j| read(BASE + j * 4) == words[j])
    }
}

// Make address, index, enable-order and readback tests independent of SDK
// files. build.rs separately verifies the actual register table against REF.
#[cfg(test)]
const TABLE: [[u32; 38]; 11] = {
    let mut rows = [[0; 38]; 11];
    let mut i = 0;
    while i < 11 {
        rows[i][0] = if i < 5 { 1 } else { 0x101 };
        let mut j = 1;
        while j < 38 {
            rows[i][j] = (i * 100 + j) as u32;
            j += 1;
        }
        i += 1;
    }
    rows
};

#[test]
fn only_calibrated_profiles_rewrite_the_captured_block() {
    for iso in 0..=51201 {
        let p = Profile::from_iso(iso);
        assert_eq!(p.is_some(), (0..11).any(|i| iso == 50 << i));
        if let Some(p) = p {
            assert_eq!(p.iso(), iso);
            assert_eq!(p.substitute(BASE - 4, 11), 11);
            assert_eq!(p.substitute(BASE + 0x98, 12), 12);
            assert_eq!(p.substitute(BASE, 0), if iso >= 1600 { 256 } else { 0 });
            for (j, &word) in TABLE[p.0].iter().enumerate() {
                assert_eq!(p.substitute(BASE + j * 4, 1), word);
            }
        }
    }
    assert!(Profile::from_iso(u32::MAX).is_none());
}

#[test]
fn only_control_bit_31_is_ignored_in_readable_words() {
    let p = Profile::from_iso(3200).unwrap();
    let mut regs = TABLE[p.0];
    regs[0] |= 1 << 31;
    let check = |words: &[u32]| p.matches(|offset| words[(offset - BASE) / 4]);
    assert!(check(&regs[..32]));
    for j in 0..32 {
        for bit in 0..32 {
            let mut corrupted = regs;
            corrupted[j] ^= 1 << bit;
            assert_eq!(check(&corrupted[..32]), j == 0 && bit == 31);
        }
    }
}
