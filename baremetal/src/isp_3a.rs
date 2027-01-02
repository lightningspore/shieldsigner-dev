// SPDX-License-Identifier: MIT
//! Exercise the existing calibrated sessions against real DUT ISP statistics.
//! Bounded feedback diagnostic; normal AWB time-share measurements; full Phase8 gate still separate.
#[cfg(feature = "full-pico-lcd")]
extern crate alloc;
use core::fmt::Write;
use shieldsigner_rkaiq as iq;
const PROFILE: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/feedback.json"));
fn load_profile() -> Result<serde_json::Value, &'static str> {
    serde_json::from_slice(PROFILE).map_err(|_| "profile-json")
}

fn white_balance(profile: &serde_json::Value) -> Result<iq::awb_session::Session, &'static str> {
    let wb = profile
        .pointer("/main_scene/0/sub_scene/0/scene_isp32/wb_v32")
        .ok_or("awb-profile-path")?;
    iq::awb_session::Session::new(wb, [2304, 1296], 1).map_err(|_| "awb-session")
}

// The white balance calibration and geometry need neither live statistics
// nor measured line timing. Keep the large session out of the capture stack.
#[cfg(feature = "full-pico-lcd")]
pub type Prepared = alloc::boxed::Box<(serde_json::Value, iq::awb_session::Session)>;

#[cfg(feature = "full-pico-lcd")]
pub fn prepare_calibration() -> Result<Prepared, &'static str> {
    let profile = load_profile()?;
    let awb = white_balance(&profile)?;
    Ok(alloc::boxed::Box::new((profile, awb)))
}

const PARAMETERS: &[u8; iq::isp32::PARAMETER_BYTES] =
    include_bytes!("../.tools/isp-initial-parameters.bin");
const AWB: &[u8; 1204] = include_bytes!("../.tools/isp-awb-sdk.bin");

#[cfg(feature = "full-pico-lcd")]
#[derive(Default)]
struct Meter {
    period_us: u32,
    scan_extended: bool,
    mean_q8: u16,
    percentiles: Option<[u8; 3]>,
    suggested_lines: u32,
    suggested_gain: u32,
    submissions: u32,
    raw_wait_us: u32,
    isp_us: u32,
    feedback_us: u32,
    bayer_nr_iso: u32,
}

// DMA has completed and the metadata barrier has run. Snapshot the
// statistics once so both translators can do byte reads from cache.
#[cfg(feature = "full-pico-lcd")]
#[repr(align(8))]
struct StatisticsSnapshot([u8; iq::statistics::BUFFER_BYTES]);

#[cfg(feature = "full-pico-lcd")]
impl StatisticsSnapshot {
    fn copy(&mut self, bytes: &[u8]) -> &[u8] {
        super::isp_copy::copy_bytes(bytes, &mut self.0);
        &self.0
    }
}

#[cfg(feature = "full-pico-lcd")]
impl Drop for StatisticsSnapshot {
    fn drop(&mut self) {
        const { assert!(iq::statistics::BUFFER_BYTES.is_multiple_of(8)) };
        for chunk in self.0.chunks_exact_mut(8) {
            // The snapshot is 8-byte aligned and every chunk starts at
            // a multiple of 8. Erase the complete block on all exits.
            unsafe { core::ptr::write_volatile(chunk.as_mut_ptr().cast::<u64>(), 0) };
        }
    }
}

pub struct Feedback {
    #[cfg(feature = "full-pico-lcd")]
    hold: super::camera::exposure_hold::Guard,
    #[cfg(feature = "full-pico-lcd")]
    meter: Meter,
    fixed_exposure: bool,
    focus: Option<[u32; 4]>,
    ae: iq::ae_session::Session,
    awb: iq::awb_session::Session,
    current_record: iq::ae_publication::Record,
    next_record: iq::ae_publication::Record,
    parameters: [u8; iq::isp32::PARAMETER_BYTES],
    active_parameters: [u8; iq::isp32::PARAMETER_BYTES],
    next_parameters: [u8; iq::isp32::PARAMETER_BYTES],
    cache: [u8; iq::isp32::AWB_GAIN_BYTES],
    measured_sdk: [u8; 1204],
    active_sdk: [u8; 1204],
    next_sdk: [u8; 1204],
    address: usize,
    pub index: u32,
    armed_at: Option<u64>,
    earliest_end: Option<u64>,
}
#[cfg(feature = "full-pico-lcd")]
fn elapsed_us(start: u64) -> u32 {
    (super::cpu::counter().wrapping_sub(start) / 24) as u32
}

impl Feedback {
    pub fn new(
        stats_address: usize,
        frame_us: u64,
        options: super::camera::CaptureOptions,
    ) -> Result<Self, &'static str> {
        let manual = options.manual;
        #[cfg(feature = "full-pico-lcd")]
        let prepared = options.prepared.map(|value| *value);
        #[cfg(not(feature = "full-pico-lcd"))]
        let prepared = None;
        #[allow(unused_mut)] // runtime camera settings optionally override the profile's AE target.
        let (mut profile, prepared_awb) = match prepared {
            Some((value, awb)) => (value, Some(awb)),
            None => (load_profile()?, None),
        };
        #[cfg(feature = "full-pico-lcd")]
        {
            // Keep the IQ's automatic shutter policy. Only change the
            // frequency selector used to prepare the AE session.
            let hz = super::runtime::board::camera_flicker_hz();
            if hz != 50 {
                let flicker = profile
                    .pointer_mut("/main_scene/0/sub_scene/0/scene_isp32/ae_calib/CommCtrl/AecAntiFlicker")
                    .ok_or("ae-flicker-profile")?;
                match hz {
                    60 => flicker["Frequency"] = "AECV2_FLICKER_FREQUENCY_60HZ".into(),
                    0 => {
                        flicker["enable"] = 0.into();
                        flicker["Frequency"] = "AECV2_FLICKER_FREQUENCY_OFF".into();
                    }
                    _ => return Err("ae-flicker-frequency"),
                }
            }
        }
        #[cfg(feature = "runtime-board")]
        {
            let target = super::runtime::camera_target();
            if target != 0 {
                let points=profile.pointer_mut("/main_scene/0/sub_scene/0/scene_isp32/ae_calib/LinearAeCtrl/DySetpoint/DySetpoint")
                .and_then(serde_json::Value::as_array_mut).ok_or("ae-target-profile")?;
                for point in points {
                    *point = serde_json::Value::from(target);
                }
            }
        }
        let sensor = iq::calibration::SensorCalibration::from_value(&profile)
            .map_err(|_| "sensor-calibration")?;
        let hi = super::i2c::read_sensor(0x320c).map_err(|_| "hts-high")?;
        let lo = super::i2c::read_sensor(0x320d).map_err(|_| "hts-low")?;
        let hts = ((hi as u32) << 8 | lo as u32) * 2;
        let _ = writeln!(
            super::cpu::Console,
            "@@ISP_3A_TIMING_INPUT hi={} lo={} frame_us={}\r",
            hi,
            lo,
            frame_us
        );
        if hts == 0 || !(30_000..40_000).contains(&frame_us) {
            return Err("measured-timing");
        }
        // Effective pixel rate inferred from actual frame period and live HTS/VTS,
        // not the Linux driver's nominal pixel-rate control. Normal VTS1360.
        let timing = iq::calibration::RuntimeTiming {
            frame_length: super::camera::CONTROL_FRAME_LINES,
            pixel_clock_mhz: (hts as f32 * super::camera::CONTROL_FRAME_LINES as f32)
                / frame_us as f32,
            line_length_pixels: hts,
        };
        let _ = writeln!(
            super::cpu::Console,
            "@@ISP_3A_TIMING hts={} vts=1360 measured_frame_us={} effective_pixel_mhz={}\r",
            hts,
            frame_us,
            timing.pixel_clock_mhz
        );
        let ae = iq::ae_session::Session::from_profile(&profile, timing, 2304, 1296)
            .map_err(|_| "ae-session")?;
        let current_record = {
            let codes = manual.unwrap_or_else(|| iq::exposure::Codes {
                integration_time: super::camera::initial_control_lines(),
                gain: 128,
            });
            let decoded = iq::exposure::decode_linear(codes, -1, sensor.conversion(timing))
                .map_err(|_| "exposure-decode")?;
            iq::ae_publication::pack(
                iq::ae_route::Point {
                    time: decoded.seconds,
                    gain: decoded.gain,
                    isp_gain: 1.,
                },
                codes,
                -1,
                iq::ae_publication::Timing {
                    frame_length: super::camera::CONTROL_FRAME_LINES,
                    line_length: hts as u16,
                    pixel_clock_mhz: timing.pixel_clock_mhz,
                },
            )
        };
        let awb = match prepared_awb {
            Some(awb) => awb,
            None => white_balance(&profile)?,
        };

        Ok(Self {
            #[cfg(feature = "full-pico-lcd")]
            hold: Default::default(),
            #[cfg(feature = "full-pico-lcd")]
            meter: Meter {
                period_us: frame_us as u32,
                bayer_nr_iso: options.bayer_nr.map_or(0, |p| p.iso()),
                ..Meter::default()
            },
            fixed_exposure: manual.is_some(),
            focus: options.focus_meter.then_some([0; 4]),
            ae,
            awb,
            current_record,
            next_record: current_record,
            parameters: *PARAMETERS,
            active_parameters: *PARAMETERS,
            next_parameters: *PARAMETERS,
            cache: [0; iq::isp32::AWB_GAIN_BYTES],
            measured_sdk: *AWB,
            active_sdk: *AWB,
            next_sdk: *AWB,
            address: stats_address,
            index: 0,
            armed_at: None,
            earliest_end: None,
        })
    }
    pub fn consume(&mut self) -> Result<(), &'static str> {
        #[cfg(feature = "full-pico-lcd")]
        let feedback_start = super::cpu::counter();
        let index = self.index;
        let _ = writeln!(
            super::cpu::Console,
            "@@ISP_HEAP frame={} bytes={}\r",
            index,
            super::heap::used()
        );
        let bytes = unsafe {
            core::slice::from_raw_parts(self.address as *const u8, iq::statistics::BUFFER_BYTES)
        };
        #[cfg(feature = "full-pico-lcd")]
        let mut snapshot = StatisticsSnapshot([0; iq::statistics::BUFFER_BYTES]);
        #[cfg(feature = "full-pico-lcd")]
        let bytes = if super::camera_preview::active() {
            snapshot.copy(bytes)
        } else {
            bytes
        };
        let stats = iq::statistics::Statistics::parse(bytes).map_err(|_| "statistics")?;
        if stats.frame_id() != index || stats.parameters_id() != index.saturating_sub(1) {
            return Err("feedback-statistics-association");
        }
        if let Some(focus) = &mut self.focus {
            // Shift only after summing the full grid. Even 225 × u32::MAX
            // then fits in a positive 30-bit MicroPython small integer.
            *focus = stats.focus_sums().ok_or("focus-no-measurement")?.map(|sum| (sum >> 10) as u32);
        }
        let measurement = iq::ae_translation::measure_linear(bytes, &self.parameters)
            .map_err(|_| "ae-translation")?
            .ok_or("ae-no-measurement")?;
        let output = self
            .ae
            .step(
                index as i32,
                [measurement.mean, 0, 0, 0],
                &measurement.histogram,
                self.current_record,
            )
            .map_err(|_| "ae-step")?;
        #[cfg(feature = "full-pico-lcd")]
        {
            let suggestion = iq::sensor_submission::linear_controls(&output.publication.final_record);
            self.meter.mean_q8 = measurement.mean;
            self.meter.percentiles = iq::ae_translation::luma_percentiles(&measurement.histogram);
            self.meter.suggested_lines = suggestion.coarse_integration_time;
            self.meter.suggested_gain = suggestion.analogue_gain_code;
        }
        // Continue AE metering for AWB, without publishing automatic
        // sensor changes when the preview requested fixed controls.
        let proposed = if self.fixed_exposure {
            self.current_record
        } else {
            output.publication.final_record
        };
        let controls = iq::sensor_submission::linear_controls(&proposed);
        let _ = writeln!(super::cpu::Console,"@@ISP_3A_AE frame={} mean_q8={} proposed_lines={} proposed_gain={} normalized_brightness={}\r",index,measurement.mean,controls.coarse_integration_time,controls.analogue_gain_code,self.ae.preprocessing.normalized_brightness);
        let mut frame = [0; iq::awb_preparation::FRAME_BYTES];
        let mut destination = iq::awb_translation::Destination {
            frame: &mut frame,
            valid: false,
            frame_info_valid: false,
            frame_id: 0,
            proxy_sequence: 0,
        };
        // The measurement snapshot below belongs to this completed frame,
        // separately from the configuration just applied by its frame-end IRQ.
        let outcome = iq::awb_translation::translate_associated(
            &stats,
            &[iq::awb_translation::Snapshot {
                id: index.saturating_sub(1),
                measurement: &self.measured_sdk,
            }],
            &mut destination,
        )
        .map_err(|_| "awb-translation")?;
        if outcome != iq::awb_translation::Outcome::Translated {
            return Err("awb-no-measurement");
        }
        let gain = f32::from_le_bytes(self.current_record[4..8].try_into().unwrap());
        let result = self
            .awb
            .process(
                &frame,
                &iq::awb_session::Input {
                    requested_update: index == 0,
                    exposure_luma: Some([self.ae.preprocessing.normalized_brightness, 0.]),
                    iso: 50. * gain,
                    site_reference: None,
                },
            )
            .map_err(|_| "awb-step")?;
        let _ = writeln!(
            super::cpu::Console,
            "@@ISP_3A_AWB frame={} complete={} gain={:?} controller_frame={}\r",
            index,
            result.complete,
            result.current_gain,
            result.controller_frame
        );
        if controls.frame_length_lines != super::camera::CONTROL_FRAME_LINES
            || f32::from_le_bytes(proposed[12..16].try_into().unwrap()) != 1.
        {
            return Err("feedback-vts-or-isp-gain-not-implemented");
        }
        self.next_parameters = self.active_parameters;
        let [red, green_red, green_blue, blue] = result.current_gain;
        iq::isp32::apply_awb_gain(
            &mut self.next_parameters,
            &mut self.cache,
            iq::isp32::WhiteBalanceGain {
                red,
                green_red,
                green_blue,
                blue,
                position: iq::isp32::ApplyPosition::Gain1,
            },
            true,
        )
        .map_err(|_| "gain-serialization")?;
        self.next_sdk = self.active_sdk;
        if result.action.reconfigure && index != 0 {
            let mut signature = [0; 64];
            let name = b"BM-AWB-NORMAL-v1";
            signature[..name.len()].copy_from_slice(name);
            self.awb
                .next_measurement(&mut self.next_sdk, &signature)
                .map_err(|_| "awb-next-measurement")?;
            iq::isp_awb_measurement::Measurement(self.next_sdk)
                .apply(&mut self.next_parameters, true);
        }

        self.next_record = proposed;
        #[cfg(feature = "full-pico-lcd")]
        {
            self.meter.feedback_us = elapsed_us(feedback_start);
        }
        Ok(())
    }
    pub fn publish_controls(&self) {
        #[cfg(feature = "runtime-board")]
        {
            let actual = iq::sensor_submission::linear_controls(&self.current_record);
            super::runtime::camera_completed(
                actual.coarse_integration_time,
                actual.analogue_gain_code,
            );
        }
    }
    // Field order shared with camera_meter in modcamera.c. Only foreground
    // preview requests can advance the frame or replace its measurement.
    #[cfg(feature = "full-pico-lcd")]
    pub fn meter_field(&self, field: u32) -> i32 {
        let m = &self.meter;
        let actual = iq::sensor_submission::linear_controls(&self.current_record);
        match field {
            0 => self.index.saturating_add(1).min(i32::MAX as u32) as i32,
            1 if m.scan_extended => {
                let base = super::camera::CONTROL_FRAME_LINES;
                ((m.period_us * u32::from(super::camera::SCAN_LINES) + base / 2) / base) as i32
            }
            1 => m.period_us as i32,
            2 => {
                let seconds = f32::from_le_bytes(self.current_record[0..4].try_into().unwrap());
                (seconds * 1_000_000. + 0.5) as i32
            }
            3 => actual.coarse_integration_time as i32,
            4 => actual.analogue_gain_code as i32,
            5 => i32::from(m.mean_q8),
            6..=8 => m.percentiles.map_or(-1, |p| i32::from(p[(field - 6) as usize])),
            9 => m.suggested_lines as i32,
            10 => m.suggested_gain as i32,
            11 => m.submissions.min(i32::MAX as u32) as i32,
            12 => i32::from(self.fixed_exposure),
            13 if self.index > 0 => m.raw_wait_us as i32,
            14 if self.index > 0 => m.isp_us as i32,
            15 => m.feedback_us as i32,
            16 => m.bayer_nr_iso as i32,
            17 => super::i2c::programmed_hz() as i32,
            18 if m.scan_extended => i32::from(super::camera::SCAN_LINES),
            18 => super::camera::CONTROL_FRAME_LINES as i32,
            // Use the white balance associated with the image, before
            // the interrupt's update for the next frame. Gain1 is Gb, Gr, B, R.
            19 | 20 => {
                let at = iq::isp32::AWB_GAIN_OFFSET + if field == 19 { 6 } else { 4 };
                u16::from_le_bytes(self.parameters[at..at + 2].try_into().unwrap()) as i32
            }
            21..=24 => self.focus.map_or(-1, |v| v[(field - 21) as usize] as i32),
            _ => -1,
        }
    }
    #[cfg(feature = "full-pico-lcd")]
    pub fn adjust_scan_timing(&mut self) -> Result<bool, &'static str> {
        // Leave calibrated line timing and the conservative exposure ceiling
        // intact. Only the interval between readouts grows. Reinitializing
        // the sensor on the next session restores the normal total.
        let gain = iq::sensor_submission::linear_controls(&self.current_record).analogue_gain_code;
        if self.fixed_exposure || self.meter.scan_extended || !(24 * 128..48 * 128).contains(&gain) {
            return Ok(false);
        }
        super::camera::extend_scan_frame()?;
        self.meter.scan_extended = true;
        Ok(true)
    }
    #[cfg(feature="full-pico-lcd")]
    pub fn arm_preview(&mut self, hold_exposure: bool) -> Result<(), &'static str> {
        let controls = iq::sensor_submission::linear_controls(&self.next_record);
        let old = iq::sensor_submission::linear_controls(&self.current_record);
        // Compare line-gain products in the same fixed linear sensor mode.
        // Keep the last latched record while reading a symbol unless a
        // sustained lighting change calls for a large exposure correction.
        if self.earliest_end.is_some() && self.hold.keep(
            hold_exposure,
            self.meter.percentiles,
            u64::from(old.coarse_integration_time) * u64::from(old.analogue_gain_code),
            u64::from(controls.coarse_integration_time) * u64::from(controls.analogue_gain_code),
        ) {
            self.next_record = self.current_record;
            return Ok(());
        }
        if self.earliest_end.is_some() && controls.coarse_integration_time == old.coarse_integration_time
            && controls.analogue_gain_code == old.analogue_gain_code {
            return Ok(());
        }
        self.armed_at = Some(super::camera::arm_stream_raw(
            controls.coarse_integration_time,
            controls.analogue_gain_code,
            self.earliest_end.is_none(),
        )?);
        self.meter.submissions = self.meter.submissions.saturating_add(1);
        Ok(())
    }
    pub fn advance(&mut self, streaming: bool) -> Result<(), &'static str> {
        let controls = iq::sensor_submission::linear_controls(&self.next_record);
        super::isp::stage_gains(&self.active_parameters, &self.next_parameters)?;
        #[cfg(feature = "full-pico-lcd")]
        let wait_start = super::cpu::counter();
        let raw = if self.armed_at.is_some() || self.earliest_end.is_some() {
            super::camera::finish_stream_raw(self.armed_at.take(), &mut self.earliest_end)?
        } else if streaming {
            super::camera::next_stream_raw(
                controls.coarse_integration_time,
                controls.analogue_gain_code,
            )?
        } else {
            super::camera::next_raw(
                controls.coarse_integration_time,
                controls.analogue_gain_code,
            )?
        };
        #[cfg(feature = "full-pico-lcd")]
        let isp_start = super::cpu::counter();
        self.address = super::isp::next_frame(raw, self.index + 1, self.index, self.focus.is_some())?;
        if self.earliest_end.is_some() { super::camera::check_stream_raw()?; }
        #[cfg(feature = "full-pico-lcd")]
        {
            self.meter.raw_wait_us = (isp_start.wrapping_sub(wait_start) / 24) as u32;
            self.meter.isp_us = elapsed_us(isp_start);
        }
        self.measured_sdk = self.active_sdk;
        self.active_sdk = self.next_sdk;
        self.parameters = self.active_parameters;
        self.active_parameters = self.next_parameters;
        self.current_record = self.next_record;
        self.index += 1;
        Ok(())
    }
}
fn run(stats_address: usize, frame_us: u64) -> Result<(), &'static str> {
    let mut state = Feedback::new(stats_address, frame_us, Default::default())?;
    for index in 0..32 {
        state.consume()?;
        if index == 31 {
            state.publish_controls();
            break;
        }
        state.advance(false)?;
    }
    Ok(())
}
pub fn diagnose(stats_address: usize, frame_us: u64, options: super::camera::CaptureOptions) {
    #[cfg(not(feature = "runtime-board"))]
    let _ = options;
    #[cfg(feature = "runtime-board")]
    if super::camera_preview::active() {
        super::camera_preview::prepare(stats_address, frame_us, options);
        return;
    }
    match run(stats_address, frame_us) {
        Ok(()) => super::put(
            b"@@ISP_3A_FEEDBACK_DIAGNOSTIC 32-frames; normal-timeshare; not-full-gate\r\n",
        ),
        Err(error) => {
            let _ = writeln!(super::cpu::Console, "@@FAIL isp-3a-diagnostic {}\r", error);
        }
    }
}
