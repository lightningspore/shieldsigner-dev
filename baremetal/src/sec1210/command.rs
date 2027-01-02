// SPDX-License-Identifier: MIT
//! SEC1210 serial packets. No caller-defined APDUs or payloads.

// 13-byte envelope plus the 19-byte T=1 SeedKeeper SELECT.
pub const MAX_TX: usize = 32;

pub fn encode(op: u32, seq: u32, buf: &mut [u8; MAX_TX]) -> Option<&[u8]> {
    // Bench profile for the observed JCOP3 ATR only. The bridge handles PPS.
    let mut row = [0u8; 9];
    let mut block = [0u8; 19];
    let (op, slot, param, body): (u8, u8, u8, &[u8]) = match op {
        0x165 => (0x65, 1, 0, &[]),
        0x65 | 0x63 => (op as u8, 0, 0, &[]),
        0x62 => (0x62, 0, 2, &[]), // explicit Class B (3 V)
        0x161 => (0x61, 0, 1, &[0x18, 0x10, 0xff, 0x4d, 0, 0xfe, 0]),
        // T=1 I-block, N(S)=0, empty SELECT by name, LRC.
        0x16f => (0x6f, 0, 0, &[0, 0, 5, 0, 0xa4, 4, 0, 0, 0xa5]),
        // SELECT Pocket Dungeon by exact AID after reset.
        0x201 => (
            0x6f,
            0,
            0,
            &[
                0x0, 0x0, 0xd, 0x0, 0xa4, 0x4, 0x0, 0x7, 0xf0, 0x53, 0x53, 0x44, 0x47, 0x1, 0x1,
                0x0, 0x59,
            ],
        ),
        // Standard and legacy Type 4 NDEF application SELECTs in sequence.
        0x202 => (
            0x6f,
            0,
            0,
            &[
                0x0, 0x0, 0xd, 0x0, 0xa4, 0x4, 0x0, 0x7, 0xd2, 0x76, 0x0, 0x0, 0x85, 0x1, 0x1, 0x0,
                0x8b,
            ],
        ),
        0x203 => (
            0x6f,
            0,
            0,
            &[
                0x0, 0x40, 0xc, 0x0, 0xa4, 0x4, 0xc, 0x7, 0xd2, 0x76, 0x0, 0x0, 0x85, 0x1, 0x0,
                0xc7,
            ],
        ),
        // Read checkpoint immediately after applet SELECT.
        0x204 => (0x6f, 0, 0, &[0, 0x40, 5, 0x80, 0x10, 0, 0, 3, 0xd6]),
        // T=1 IFSD 96.
        0x300 => (0x6f, 0, 0, &[0, 0xc1, 1, 96, 0xa0]),
        // N(S) alternates across SELECTs. Only use GET STATUS after a
        // successful wallet SELECT, with the next block number.
        0x301 | 0x302 | 0x310..=0x315 => {
            let (pcb, apdu): (u8, &[u8]) = match op {
                0x301 | 0x314 => (
                    if op == 0x301 { 0 } else { 0x40 },
                    b"\x00\xa4\x04\x00\x07\xf0SSIM\x01\x01\x00",
                ),
                0x302 => (0, b"\x00\xa4\x04\x00\x07\xf0SSMV\x01\x01\x00"),
                0x310 => (0, b"\x00\xa4\x04\x00\x0aSeedKeeper"),
                0x311 | 0x315 => (
                    if op == 0x311 { 0x40 } else { 0 },
                    b"\x00\xa4\x04\x00\x08SatoChip",
                ),
                0x312 => (0x40, b"\xb0\x3c\x00\x00"),
                0x313 => (0, b"\xb0\x3c\x00\x00"),
                _ => return None,
            };
            let end = 3 + apdu.len();
            block[1] = pcb;
            block[2] = apdu.len() as u8;
            block[3..end].copy_from_slice(apdu);
            block[end] = block[..end].iter().fold(0, |a, b| a ^ b);
            (0x6f, 0, 0, &block[..=end])
        }
        // The longest demo is 300 blocks of 80 bytes.
        0x400..=0x52b => {
            let offset = ((op - 0x400) * 80) as u16;
            let pcb = if op & 1 == 0 { 0x40 } else { 0 };
            row[..8].copy_from_slice(&[
                0,
                pcb,
                5,
                0x80,
                0x30,
                (offset >> 8) as u8,
                offset as u8,
                80,
            ]);
            row[8] = row[..8].iter().fold(0, |a, x| a ^ x);
            (0x6f, 0, 0, &row)
        }
        // T=1 S(WTX response). Echo a legal multiplier in the information
        // byte and in CCID bBWI. This is a control block, never an APDU.
        0x601..=0x63b => {
            let m = (op - 0x600) as u8;
            block[..5].copy_from_slice(&[0, 0xe3, 1, m, 0xe2 ^ m]);
            (0x6f, 0, m, &block[..5])
        }
        // GET DATA for key descriptors and card recognition. No key material.
        0x1e0 => (
            0x6f,
            0,
            0,
            &[0x0, 0x40, 0x5, 0x80, 0xca, 0x0, 0xe0, 0x0, 0xef],
        ),
        0x166 => (
            0x6f,
            0,
            0,
            &[0x0, 0x0, 0x5, 0x80, 0xca, 0x0, 0x66, 0x0, 0x29],
        ),
        // R-blocks acknowledging chained card replies, N(R)=0 or 1.
        0x180 => (0x6f, 0, 0, &[0, 0x80, 0, 0x80]),
        0x190 => (0x6f, 0, 0, &[0, 0x90, 0, 0x90]),
        _ => return None,
    };
    if seq > 255 {
        return None;
    }
    let tx = buf.get_mut(..13 + body.len())?;
    tx[..12].copy_from_slice(&[
        3,
        6,
        op,
        body.len() as u8,
        0,
        0,
        0,
        slot,
        seq as u8,
        param,
        0,
        0,
    ]);
    let end = tx.len() - 1;
    tx[12..end].copy_from_slice(body);
    tx[end] = tx[..end].iter().fold(0, |a, b| a ^ b);
    Some(tx)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(op: u32, pcb: u8, data: &[u8]) {
        let mut out = [0xff; MAX_TX];
        let packet = encode(op, 0xa8, &mut out).unwrap();
        let len = data.len() as u8;
        assert_eq!(
            &packet[..12],
            &[3, 6, 0x6f, len + 4, 0, 0, 0, 0, 0xa8, 0, 0, 0]
        );
        let block = &packet[12..packet.len() - 1];
        assert_eq!(&block[..3], &[0, pcb, len]);
        assert_eq!(&block[3..block.len() - 1], data);
        assert_eq!(block.iter().fold(0, |a, b| a ^ b), 0);
        assert_eq!(packet.iter().fold(0, |a, b| a ^ b), 0);
    }

    #[test]
    fn discovery_and_wallet_status() {
        check(0x310, 0, b"\x00\xa4\x04\x00\x0aSeedKeeper");
        check(0x311, 0x40, b"\x00\xa4\x04\x00\x08SatoChip");
        check(0x315, 0, b"\x00\xa4\x04\x00\x08SatoChip");
        check(0x312, 0x40, &[0xb0, 0x3c, 0, 0]);
        check(0x313, 0, &[0xb0, 0x3c, 0, 0]);
    }

    #[test]
    fn wait_extension_is_a_bounded_supervisory_block() {
        for m in 1..=59u8 {
            let mut buf = [0; MAX_TX];
            let tx = encode(0x600 + u32::from(m), 42, &mut buf).unwrap();
            assert_eq!(&tx[..12], &[3, 6, 0x6f, 5, 0, 0, 0, 0, 42, m, 0, 0]);
            assert_eq!(&tx[12..17], &[0, 0xe3, 1, m, 0xe2 ^ m]);
            assert_eq!(tx.iter().fold(0, |a, b| a ^ b), 0);
        }
    }

    #[test]
    fn existing_demo_profiles_and_bounded_reads() {
        let gallery = &[0, 0xa4, 4, 0, 7, 0xf0, 0x53, 0x53, 0x49, 0x4d, 1, 1, 0];
        check(0x301, 0, gallery);
        check(0x314, 0x40, gallery);
        check(
            0x302,
            0,
            &[0, 0xa4, 4, 0, 7, 0xf0, 0x53, 0x53, 0x4d, 0x56, 1, 1, 0],
        );
        for i in 0..300 {
            let offset = (i * 80u32).to_be_bytes();
            check(
                0x400 + i,
                if i % 2 == 0 { 0x40 } else { 0 },
                &[0x80, 0x30, offset[2], offset[3], 80],
            );
        }
    }

    #[test]
    fn explicit_voltage_only_and_no_generic_transfer() {
        let mut out = [0; MAX_TX];
        let power = encode(0x62, 255, &mut out).unwrap();
        assert_eq!(&power[..12], &[3, 6, 0x62, 0, 0, 0, 0, 0, 255, 2, 0, 0]);
        assert!(encode(0x62, 256, &mut out).is_none());
        for op in [
            0x6f,
            0x303,
            0x30f,
            0x316,
            0x3ff,
            0x52c,
            0x600,
            0x63c,
            u32::MAX,
        ] {
            assert!(encode(op, 0, &mut out).is_none());
        }
    }
}
