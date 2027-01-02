// SPDX-License-Identifier: MIT
//! Probe the two reconstructed sections around the vendor's peak finder.
use serde_json::Value;
use shieldsigner_rkaiq::afd::{self, Extrema, Spectrum};

pub fn run(v: &Value) -> String {
    let data = |k: &str| {
        v[k].as_array()
            .unwrap()
            .iter()
            .map(|x| u8::try_from(x.as_u64().unwrap()).unwrap())
            .collect::<Vec<_>>()
    };
    let n = |k: &str| u32::try_from(v[k].as_u64().unwrap()).unwrap();
    let extrema = |k: &str| Extrema {
        count: v[k][0].as_u64().unwrap() as u32,
        first: v[k][1].as_u64().unwrap() as u32,
        spacing: v[k][2].as_f64().unwrap() as f32,
    };
    let mut signal = vec![0f32; n("height") as usize];
    afd::row_signal(
        &data("before"),
        &data("after"),
        n("width") as usize,
        &mut signal,
    )
    .unwrap();
    let result = afd::classify(
        v["line"].as_f64().unwrap() as f32,
        n("stride"),
        n("height"),
        extrema("peaks"),
        extrema("valleys"),
        Spectrum {
            length: n("fft"),
            bin: n("bin"),
            strong_peaks: n("strong"),
        },
    )
    .unwrap();
    let mut bits = vec![result.present as u32, result.estimated_mains_hz.to_bits()];
    bits.extend(signal.into_iter().map(f32::to_bits));
    bits.iter()
        .map(|x| format!("{x:08x}"))
        .collect::<Vec<_>>()
        .join(",")
}
