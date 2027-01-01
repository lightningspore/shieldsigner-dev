// SPDX-License-Identifier: MIT
//! Convert the pinned SC3336 Bayer 2D calibration into bounded ISP32
//! register profiles on the host. No extra JSON parsing in the preview loop.
use shieldsigner_rkaiq::{
    baynr_frame::{Information, State},
    isp32, isp_baynr,
};

#[path = "src/isp_replay_data.rs"]
mod replay;

// Match isp_baynr_config() in the pinned SDK isp_params_v32.c. The only
// supported case here is the captured, enabled, linear, no-BAY3D path.
fn registers(iso: u32, calibration: &serde_json::Value) -> [u32; 38] {
    let info = Information {
        seconds: 0.01,
        gains: [iso as f32 / 50., 1., 1.],
        blc_predgain: 1.,
        snr_mode: 0,
        gray: false,
        bay3d_enabled: false,
        force: true,
    };
    let (_, fixed) = State::seeded(calibration, info).expect("linear BAYNR calibration");
    let mut params = [0; isp32::PARAMETER_BYTES];
    isp_baynr::apply(&mut params, &fixed);
    let b = &params[isp_baynr::OFFSET..][..isp_baynr::BYTES];
    let half = |n: usize| u16::from_le_bytes(b[n..n + 2].try_into().unwrap()) as u32;
    let word = |n: usize| u32::from_le_bytes(b[n..n + 4].try_into().unwrap());
    assert_eq!((fixed[4], b[0], b[1], b[3]), (1, 0, 0, 0));
    assert!(b[2] <= 1);
    let mut words = [0; 38];
    words[0] = 1 | (u32::from(b[2]) << 8);
    words[1] = (half(4) << 16) | half(6);
    words[2] = half(8);
    words[3] = half(10);
    words[4] = (half(12) << 16) | half(14);
    words[5] = (half(16) << 16) | half(18);
    for j in 0..16 {
        words[6 + j] = word(20 + j * 4);
    }
    words[22] = (half(84) << 20) | (half(86) << 10) | half(88);
    words[23] = (half(90) << 16) | half(92);
    words[24] = word(94) & 0xfffff;
    for j in 0..13 {
        words[25 + j] = word(98 + j * 4);
    }
    words
}

pub fn generate(scene: &serde_json::Value, out: &std::path::Path) {
    let cal = &scene["bayer2dnr_v23"];
    let mut profiles = [[0u32; 38]; 11];
    for (i, profile) in profiles.iter_mut().enumerate() {
        *profile = registers(50 << i, cal);
    }
    // Prove both address order and the complete ISO 50 baseline against
    // the measured SC3336 replay before substituting any fields.
    let mut writes = replay::MEASUREMENT_WRITES
        .iter()
        .copied()
        .filter(|(offset, _, _)| (0x3a00..=0x3a94).contains(offset));
    assert_eq!(writes.next(), Some((0x3a00, 0, 0)));
    for j in 1..38 {
        assert_eq!(writes.next(), Some((0x3a00 + j * 4, profiles[0][j], 0)));
    }
    assert_eq!(writes.next(), Some((0x3a00, profiles[0][0], 0)));
    assert_eq!(writes.next(), None);
    for profile in &profiles {
        for (j, &word) in profile.iter().enumerate() {
            // Only Gaussian guidance, bilateral thresholds/weight,
            // sigma_y and gain_y can vary in this calibration family.
            if !matches!(j, 0|4|5|14..=21|30..=37) {
                assert_eq!(word, profiles[0][j], "Unexpected BAYNR change at {j}");
            }
        }
    }
    std::fs::write(
        out.join("baynr.rs"),
        format!("pub static TABLE: [[u32; 38]; 11] = {profiles:?};\n"),
    )
    .unwrap();
}
