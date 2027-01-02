// SPDX-License-Identifier: MIT
//! Linear AfdProc row measurements and final decision (Thumb 0x117870).
//! Peak extraction and the spectrum are supplied by the caller. These probes
//! do not enable automatic flicker control in the camera.

use crate::InvalidInput;

const WINDOW: [f32; 5] = [0.1525, 0.2218, 0.2514, 0.2218, 0.1525];

/// Linear, equal-exposure thumbnails. Each output element covers one input row.
pub fn row_signal(
    before: &[u8],
    after: &[u8],
    width: usize,
    output: &mut [f32],
) -> Result<(), InvalidInput> {
    let height = output.len();
    if !(1..=65535).contains(&width)
        || !(5..=65535).contains(&height)
        || width * height != before.len()
        || after.len() != before.len()
    {
        return Err(InvalidInput::Length);
    }
    let (mut old, mut new, mut sum) = (0f32, 0f32, 0f32);
    // The native loop carries the previous row's *mean* into the next sum.
    for ((a, b), target) in before
        .chunks_exact(width)
        .zip(after.chunks_exact(width))
        .zip(output.iter_mut())
    {
        for (&x, &y) in a.iter().zip(b) {
            old += x as f32;
            new += y as f32;
        }
        old /= width as f32;
        new /= width as f32;
        *target = new - old;
        sum += *target;
    }
    let mean = sum / height as f32;
    // Five taps, repeat the boundary values. Keep the two original samples
    // that would otherwise be lost while filtering in place.
    let mut last = [output[0] - mean; 2];
    for i in 0..height {
        let here = output[i] - mean;
        let window = [
            last[0],
            last[1],
            here,
            output[(i + 1).min(height - 1)] - mean,
            output[(i + 2).min(height - 1)] - mean,
        ];
        output[i] = window
            .into_iter()
            .zip(WINDOW)
            .fold(0., |acc, (x, c)| libm::fmaf(x, c, acc));
        last = [last[1], here];
    }
    Ok(())
}

#[derive(Debug, Clone, Copy)]
pub struct Extrema {
    pub count: u32,
    pub first: u32,
    pub spacing: f32,
}

#[derive(Debug, Clone, Copy)]
pub struct Spectrum {
    pub length: u32,
    pub bin: u32,
    pub strong_peaks: u32,
}

/// The frequency estimate is populated even when the candidate is rejected.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Decision {
    pub present: bool,
    pub estimated_mains_hz: f32,
}

/// Evaluate an AFD candidate for a thumbnail sampled every `stride` sensor lines.
pub fn classify(
    line_seconds: f32,
    stride: u32,
    height: u32,
    peaks: Extrema,
    valleys: Extrema,
    spectrum: Spectrum,
) -> Result<Decision, InvalidInput> {
    if !line_seconds.is_finite() || !peaks.spacing.is_finite() || !valleys.spacing.is_finite() {
        return Err(InvalidInput::NonFinite);
    }
    if !(5..=65535).contains(&height)
        || !(1..=65535).contains(&stride)
        || !(height..=65535).contains(&spectrum.length)
        || !spectrum.length.is_power_of_two()
        || spectrum.bin >= spectrum.length / 2
        || peaks.count > height
        || valleys.count > height
        || (spectrum.bin == 0) != (spectrum.strong_peaks == 0)
    {
        return Err(InvalidInput::Length);
    }
    if line_seconds <= 0.0 || peaks.spacing < 0.0 || valleys.spacing < 0.0 {
        return Err(InvalidInput::DegenerateRange);
    }
    // A peakless spectrum uses index zero. The original takes a reciprocal
    // of an infinite interval here. Preserve the observed zero result directly.
    if spectrum.bin == 0 {
        return Ok(Decision {
            present: false,
            estimated_mains_hz: 0.0,
        });
    }
    let period = |hz: f64| ((1.0 / hz) / f64::from(line_seconds) / f64::from(stride)) as f32;
    let fast = period(120.);
    let slow = period(100.);
    if !fast.is_finite() || !slow.is_finite() {
        return Err(InvalidInput::DegenerateRange);
    }
    let min_count = libm::roundf(height as f32 / slow) as i32 - 1;
    let max_count = libm::roundf(height as f32 / fast) as i32;
    let spacing_ok =
        |x: f32| (0.8 * f64::from(fast)..=1.2 * f64::from(slow)).contains(&f64::from(x));
    let regular =
        |e: Extrema| (min_count..=max_count).contains(&(e.count as i32)) && spacing_ok(e.spacing);
    let pair = peaks.count == 1
        && valleys.count == 1
        && spacing_ok(2.0 * peaks.first.abs_diff(valleys.first) as f32);
    let edge = |hz: f32| line_seconds * hz * spectrum.length as f32 * stride as f32;
    let low = libm::floorf(edge(100.)) as u32;
    let high = libm::ceilf(edge(120.)) as u32;
    let interval = ((spectrum.length * stride) as f32 / spectrum.bin as f32) * line_seconds;
    if !interval.is_finite() || !(1.0 / interval).is_finite() {
        return Err(InvalidInput::DegenerateRange);
    }
    Ok(Decision {
        present: spectrum.strong_peaks <= 2
            && (low..=high).contains(&spectrum.bin)
            && (regular(peaks) || regular(valleys) || pair),
        estimated_mains_hz: (1.0 / interval) * 0.5,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn flat_rows_and_invalid_dimensions() {
        let mut signal = [7.; 9];
        row_signal(&[71; 54], &[71; 54], 6, &mut signal).unwrap();
        assert_eq!(signal, [0.; 9]);
        assert_eq!(
            row_signal(&[0; 10], &[0; 8], 2, &mut signal),
            Err(InvalidInput::Length)
        );
    }

    #[test]
    fn only_lighting_bins_pass() {
        let peaks = Extrema {
            count: 3,
            first: 5,
            spacing: 23.0,
        };
        let decide = |strong_peaks, bin| {
            classify(
                1. / 40800.,
                16,
                81,
                peaks,
                peaks,
                Spectrum {
                    length: 128,
                    strong_peaks,
                    bin,
                },
            )
            .unwrap()
        };
        assert_eq!(
            decide(0, 0),
            Decision {
                present: false,
                estimated_mains_hz: 0.
            }
        );
        assert!(!decide(1, 3).present);
        for index in 5..=7 {
            assert!(decide(2, index).present);
            assert!(!decide(3, index).present);
        }
        assert!(!decide(1, 4).present);
        assert!(!decide(1, 8).present);
        assert_eq!(decide(1, 6).estimated_mains_hz, 59.765625);
    }

    #[test]
    fn single_peak_and_valley_use_their_separation() {
        let one = Extrema {
            count: 1,
            first: 0,
            spacing: 0.,
        };
        let cand = Spectrum {
            length: 128,
            bin: 5,
            strong_peaks: 1,
        };
        let pair = |distance| {
            classify(
                1. / 40800.,
                16,
                81,
                one,
                Extrema {
                    first: distance,
                    ..one
                },
                cand,
            )
        };
        assert!(pair(12).unwrap().present);
        assert!(!pair(4).unwrap().present);
        assert!(classify(0.0, 16, 81, one, one, cand).is_err());
        assert!(classify(f32::NAN, 16, 81, one, one, cand).is_err());
    }
}
