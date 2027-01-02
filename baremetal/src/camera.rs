// SPDX-License-Identifier: MIT
//! Original raw-camera diagnostic: named SC3336 and RV1103 receiver drivers.
//! Phase7 passed; optional ISP diagnostic consumes the last completed raw buffer.
#[cfg(feature = "full-pico-lcd")]
pub(crate) mod exposure_hold;
mod receiver;
mod sc3336;
#[cfg(feature = "full-pico-lcd")]
pub(crate) use sc3336::{extend_scan_frame, SCAN_LINES};
mod sensor_mode;
use core::arch::asm;
use core::fmt::Write;
use core::ptr::{read_volatile, write_volatile};
const CIF: usize = 0xffa10000;
const BUFFERS: [usize; 2] = [0x03000000, 0x03400000];
const FRAME_BYTES: usize = receiver::FRAME_BYTES;
#[cfg(feature = "isp-3a-test")]
pub const CONTROL_FRAME_LINES: u32 = sc3336::FRAME_LINES as u32;
#[cfg(all(feature = "isp-3a-test", not(feature = "runtime-board")))]
pub const CONTROL_INITIAL_LINES: u32 = sc3336::NORMAL_EXPOSURE as u32;
#[cfg(feature = "isp-3a-test")]
pub fn initial_control_lines() -> u32 {
    #[cfg(feature = "runtime-board")]
    {
        super::runtime::camera_seed()
    }
    #[cfg(not(feature = "runtime-board"))]
    {
        CONTROL_INITIAL_LINES
    }
}
unsafe fn read(address: usize) -> u32 {
    read_volatile(address as *const u32)
}
unsafe fn write(address: usize, value: u32) {
    write_volatile(address as *mut u32, value);
    asm!("dsb sy", options(nostack));
}
unsafe fn masked(address: usize, mask: u32, value: u32) {
    write(address, (mask << 16) | (value & mask));
}
fn delay_us(us: u64) {
    let start = super::cpu::counter();
    while super::cpu::counter().wrapping_sub(start) < us * 24 {}
}
unsafe fn prepare_receiver() {
    // REF's measured clock mux selects the24MHz oscillator despite the sensor
    // mode's27MHz nominal declaration. Match the live reference for Phase7.
    masked(0xff3b036c, 3, 2);
    super::put(b"@@CAM_MCLK reference-mux-xin24m target_hz=24000000\r\n");
    // Preserve inherited PLLs. VI root mux0 matches REF; actual inherited rates may differ.
    masked(0xff3b4300, 0x7f, 0);
    // VI bus roots, VICAP d/a/h clocks, external input gates; retain unrelated ISP gates.
    masked(0xff3b4800, 0xfc07, 0);
    masked(0xff3b4804, 0x401f, 0);
    // VICAP wrapper PCLK in VEPU domain, required by the REF device tree.
    masked(0xff3ba800, 1 << 14, 0);
    // Reset only VICAP/CSI0/D-PHY, then release while their clocks are running.
    masked(0xff3b4a00, 0xfc00, 0xfc00);
    masked(0xff3b4a04, 0x4017, 0x4017);
    delay_us(10);
    masked(0xff3b4a00, 0xfc00, 0);
    masked(0xff3b4a04, 0x4017, 0);
    delay_us(10);
    let _ = writeln!(
        super::cpu::Console,
        "@@CAM_CLOCK sel={:#x} gate0={:#x} gate1={:#x}\r",
        read(0xff3b4300),
        read(0xff3b4800),
        read(0xff3b4804)
    );
    for base in BUFFERS {
        for offset in (0..FRAME_BYTES).step_by(4) {
            write_volatile((base + offset) as *mut u32, 0xa5a5a5a5);
        }
    }
    asm!("dsb sy", options(nostack));
}
#[cfg(feature = "camera-replay")]
fn replay() -> Result<(), &'static str> {
    for &(kind, address, value, delay) in super::camera_replay_data::SETUP {
        delay_us(delay as u64);
        if kind == 2 {
            if address > 65535 || value > 255 {
                return Err("sensor-width");
            }
            if address == 0x100 && value == 1 {
                // User-authorized lights-out test: near full-frame integration,
                // sensor analog gain stage0x5f and4x digital gain. Not an AE result.
                for (register, value) in [
                    (0x3e00, 7),
                    (0x3e01, 255),
                    (0x3e02, 0x70),
                    (0x3e06, 3),
                    (0x3e07, 0x80),
                    (0x3e09, 0x5f),
                ] {
                    super::i2c::write_sensor(register, value)?;
                }
                super::put(b"@@CAM_SETTINGS exposure_lines=32759 vts=32767 again=0x5f dgain=0x03 fine=0x80\r\n");
                if cfg!(feature = "camera-pattern") {
                    // Keep diagnostic bars below clipping; high scene gain also
                    // amplifies sensor-generated values on this sensor.
                    for (register, value) in [
                        (0x3e00, 0),
                        (0x3e01, 8),
                        (0x3e02, 0),
                        (0x3e06, 0),
                        (0x3e07, 0x80),
                        (0x3e09, 0),
                    ] {
                        super::i2c::write_sensor(register, value)?;
                    }
                    // Sensor driver documents bit3; preserve the observed other bits.
                    super::i2c::write_sensor(0x4501, 0xcc)?;
                    super::put(b"@@CAM_PATTERN exposure_lines=128 unity_gain; sensor-generated; not a real-scene gate\r\n");
                }
            }
            super::i2c::write_sensor(address as u16, value as u8)?;
            if address == 0x103 {
                delay_us(5000);
            }
        } else {
            let allowed = if kind == 1 {
                address == 0xff050014
            } else {
                (0xffa10000..0xffa30000).contains(&address)
                    || (0xff3e8000..0xff3f0000).contains(&address)
            };
            if !allowed || address & 3 != 0 {
                return Err("mmio-range");
            }
            unsafe {
                // Polling capture: leave interrupt sources disabled at the peripheral.
                write(address, if address == CIF + 0x174 { 0 } else { value });
            }
        }
    }
    Ok(())
}
#[cfg(not(feature = "camera-replay"))]
fn configure_sensor() -> Result<(), &'static str> {
    let pattern = cfg!(feature = "camera-pattern");
    #[cfg(feature = "full-pico-lcd")]
    if super::camera_preview::active() {
        super::i2c::set_preview_speed(true);
        if super::i2c::programmed_hz() == 375_000
            && super::i2c::read_id(0x30, false, false) == Ok(0xcc41)
            && sc3336::configure(pattern).is_ok()
        {
            return Ok(());
        }
        // Before stream-on, retry the whole sequence from sensor reset.
        // Do not retry individual writes or relax any readback checks.
        super::i2c::set_preview_speed(false);
        if super::i2c::programmed_hz() != 100_000
            || super::i2c::read_id(0x30, false, false) != Ok(0xcc41)
        {
            return Err("sensor-retry-id");
        }
    }
    sc3336::configure(pattern)
}

fn configure_camera() -> Result<(), &'static str> {
    #[cfg(feature = "camera-replay")]
    {
        super::put(b"@@CAM_DRIVER legacy-reference-replay\r\n");
        replay()
    }
    #[cfg(not(feature = "camera-replay"))]
    {
        super::put(b"@@CAM_DRIVER named-sc3336-rv1103\r\n");
        unsafe {
            receiver::configure();
        }
        configure_sensor()?;
        if cfg!(feature = "isp-3a-test") {
            Ok(())
        } else {
            sc3336::start()
        }
    }
}
pub(crate) fn stop_stream() -> Result<(), &'static str> {
    let result = sc3336::stop();
    receiver::stop();
    delay_us(10000);
    result
}
#[cfg(not(feature = "isp-test"))]
fn sample(base: usize, x: usize, y: usize) -> u8 {
    let bit = x * 10;
    let address = base + y * 3072 + bit / 8;
    unsafe {
        let word = (read_volatile(address as *const u8) as u32)
            | ((read_volatile((address + 1) as *const u8) as u32) << 8)
            | ((read_volatile((address + 2) as *const u8) as u32) << 16);
        ((word >> (bit % 8 + 2)) & 255) as u8
    }
}
#[cfg(not(feature = "isp-test"))]
fn preview(base: usize) {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    super::put(b"@@RGB_BEGIN 192 108\r\n");
    for y in 0..108 {
        super::put(b"@@RGB ");
        for x in 0..192 {
            let sx = x * 12;
            let sy = y * 12;
            let b = sample(base, sx, sy);
            let r = sample(base, sx + 1, sy + 1);
            let g = ((sample(base, sx + 1, sy) as u16 + sample(base, sx, sy + 1) as u16) / 2) as u8;
            for value in [r, g, b] {
                super::put(&[HEX[(value >> 4) as usize], HEX[(value & 15) as usize]]);
            }
        }
        super::put(b"\r\n");
    }
    super::put(b"@@RGB_END\r\n");
}
#[derive(Default)]
pub(crate) struct CaptureOptions {
    #[cfg(feature = "isp-test")]
    pub focus_meter: bool,
    #[cfg(feature = "full-pico-lcd")]
    pub prepared: Option<super::isp_3a::Prepared>,
    #[cfg(feature = "full-pico-lcd")]
    pub bayer_nr: Option<super::isp_bayer::Profile>,
    #[cfg(feature = "full-pico-lcd")]
    pub preview_color: Option<shieldsigner_rkaiq::isp_color::ColorProcessing>,
    #[cfg(feature = "isp-3a-test")]
    pub manual: Option<shieldsigner_rkaiq::exposure::Codes>,
}

pub fn run() {
    run_with(CaptureOptions::default());
}

pub(crate) fn run_with(options: CaptureOptions) {
    #[cfg(not(feature = "isp-test"))]
    let _ = options;
    #[cfg(feature = "full-pico-lcd")]
    let mut options = options;
    if let Err(error) = super::i2c::init_with(|| {
        #[cfg(feature = "full-pico-lcd")]
        if super::camera_preview::active() {
            options.prepared = Some(super::isp_3a::prepare_calibration()?);
        }
        Ok(())
    }) {
        let _ = writeln!(super::cpu::Console, "@@FAIL camera-init {}\r", error);
        return;
    }
    let id = super::i2c::read_id(0x30, false, false);
    let _ = writeln!(super::cpu::Console, "@@CAM_SENSOR {:?}\r", id);
    if id != Ok(0xcc41) {
        super::put(b"@@FAIL camera-sensor-id\r\n");
        return;
    }
    unsafe {
        prepare_receiver();
    }
    if let Err(error) = configure_camera() {
        let _ = writeln!(super::cpu::Console, "@@FAIL camera-configure {}\r", error);
        let _ = stop_stream();
        return;
    }
    #[cfg(feature = "full-pico-lcd")]
    if let Some(codes) = options.manual {
        // Apply before streaming, including the usual register readbacks.
        // The first statistics record must describe these same controls.
        if let Err(error) = sc3336::apply_linear(codes.integration_time, codes.gain) {
            let _ = writeln!(super::cpu::Console, "@@FAIL camera-manual {}\r", error);
            let _ = stop_stream();
            return;
        }
    }
    // Configuration readbacks for comparison with REF. No full-range claim;
    // frame/interrupt status values are dynamic and must be interpreted separately.
    for &address in super::camera_replay_data::READBACK {
        let _ = writeln!(
            super::cpu::Console,
            "@@CAM_REG {:#010x} {:#010x}\r",
            address,
            unsafe { read(address) }
        );
    }
    let mut last_buffer = 0;
    #[cfg(feature = "isp-3a-test")]
    if let Err(error) = sc3336::start() {
        let _ = writeln!(super::cpu::Console, "@@FAIL camera-start {}\r", error);
        return;
    }
    let mut previous_buffer = None;
    let mut first_end = 0;
    let mut last_end = 0;
    // Discard two frames after configuring the sensor. The third end
    // proves a return to the first slot and gives two complete periods.
    // Retain the ten-frame diagnostic for still capture and bring-up.
    #[cfg(feature = "full-pico-lcd")]
    let frames = if super::camera_preview::active() { 3 } else { 10 };
    #[cfg(not(feature = "full-pico-lcd"))]
    let frames = 10;
    for frame in 0..frames {
        let start = super::cpu::counter();
        loop {
            let status = receiver::status();
            let completed = match receiver::completed_buffer(status) {
                Ok(completed) => completed,
                Err(error) => {
                    let _ = writeln!(
                        super::cpu::Console,
                        "@@FAIL camera-status {} {:#x}\r",
                        error,
                        status
                    );
                    let _ = stop_stream();
                    return;
                }
            };
            if let Some(buffer) = completed {
                if previous_buffer == Some(buffer)
                    || (frame > 0 && super::cpu::counter() - start > 28_800_000)
                {
                    super::put(b"@@FAIL camera-frame-sequence\r\n");
                    let _ = stop_stream();
                    return;
                }
                last_buffer = buffer;
                let end = super::cpu::counter();
                // Validate each preview period individually before using
                // their mean for exposure timing and RAW slot ownership.
                #[cfg(feature = "full-pico-lcd")]
                if frames != 10 && frame > 0
                    && !(30_000 * 24..=40_000 * 24).contains(&end.wrapping_sub(last_end))
                {
                    super::put(b"@@FAIL camera-frame-period\r\n");
                    let _ = stop_stream();
                    return;
                }
                last_end = end;
                if frame == 0 {
                    first_end = last_end;
                }
                previous_buffer = Some(buffer);
                receiver::acknowledge(status);
                // At30fps the vertical blank is shorter than a UART log line.
                // Stop on the last frame boundary before printing, avoiding a
                // mid-packet stop that leaves CSI/VICAP size-error state.
                if cfg!(feature = "isp-3a-test") && frame + 1 == frames {
                    if let Err(error) = pause_or_stop() {
                        let _ = writeln!(
                            super::cpu::Console,
                            "@@FAIL camera-boundary-stop {}\r",
                            error
                        );
                        return;
                    }
                }
                let _ = writeln!(
                    super::cpu::Console,
                    "@@CAM_FRAME {} status={:#x} buffer={} us={}\r",
                    frame,
                    status,
                    last_buffer,
                    (super::cpu::counter() - start) / 24
                );
                break;
            }
            if super::cpu::counter() - start > 120000000 {
                let _ = writeln!(
                    super::cpu::Console,
                    "@@FAIL camera-frame-timeout status={:#x} ctrl={:#x} phy={:#x}\r",
                    status,
                    unsafe { read(CIF + 0x100) },
                    unsafe { read(0xff3e8000) }
                );
                let _ = stop_stream();
                return;
            }
        }
    }
    if let Err(error) = pause_or_stop() {
        let _ = writeln!(super::cpu::Console, "@@FAIL camera-stop {}\r", error);
        return;
    }
    let base = BUFFERS[last_buffer];
    // In preview verify both slots, stopping at the first changed word
    // in each. Preserve the exact diagnostic count for the selected slot.
    let changed = |slot: usize| {
        (0..FRAME_BYTES)
            .step_by(4)
            .filter(move |offset| unsafe { read(slot + offset) } != 0xa5a5a5a5)
    };
    let received = if frames == 10 {
        let count = changed(base).count();
        let _ = writeln!(super::cpu::Console, "@@CAM_DMA changed_words={}\r", count);
        count != 0
    } else {
        BUFFERS.into_iter().all(|slot| changed(slot).next().is_some())
    };
    if !received {
        super::put(b"@@FAIL camera-dma-unchanged\r\n");
        return;
    }
    #[cfg(not(feature = "isp-test"))]
    preview(base);
    if frames == 10 {
        super::put(b"@@PASS camera-raw-ten-frames\r\n");
    }
    #[cfg(feature = "isp-test")]
    super::isp::run(base, (last_end - first_end) / ((frames - 1) * 24), options);
}

/// Bounded stop/configure/start cycle. Discard two frames for sensor latch
/// settling and return the third completed buffer, rather than assuming that
/// an I2C acknowledgement associates a setting with the immediately next frame.
#[cfg(feature = "isp-3a-test")]
pub fn next_raw(lines: u32, gain: u32) -> Result<usize, &'static str> {
    sc3336::apply_linear(lines, gain)?;
    unsafe {
        receiver::configure();
    }
    sc3336::start()?;
    let result = (|| {
        let mut previous = None;
        let mut last = 0;
        for _ in 0..3 {
            let start = super::cpu::counter();
            loop {
                let status = receiver::status();
                let completed = receiver::completed_buffer(status).map_err(|error| {
                    let _ = writeln!(
                        super::cpu::Console,
                        "@@CAM_FEEDBACK_ERROR status={:#x} csi_err1={:#x} csi_err2={:#x}\r",
                        status,
                        unsafe { read(0xffa20020) },
                        unsafe { read(0xffa20024) }
                    );
                    error
                })?;
                if let Some(buffer) = completed {
                    if previous == Some(buffer) {
                        return Err("feedback-raw-sequence");
                    }
                    previous = Some(buffer);
                    last = buffer;
                    receiver::acknowledge(status);
                    break;
                }
                if super::cpu::counter() - start > 120_000_000 {
                    return Err("feedback-raw-timeout");
                }
            }
        }
        Ok(BUFFERS[last])
    })();
    let stopped = stop_stream();
    match (result, stopped) {
        (Ok(base), Ok(())) => Ok(base),
        (Err(e), _) | (_, Err(e)) => Err(e),
    }
}

fn pause_or_stop()->Result<(),&'static str>{
    #[cfg(feature="runtime-board")]
    if super::camera_preview::active(){receiver::stop();return Ok(());}
    stop_stream()
}
/// Sensor stays on. Capture three frames after live controls for latch settling;
/// pause only CIF at the completed boundary, so RAW and NV12 have one owner.
#[cfg(feature="isp-3a-test")]
pub fn next_stream_raw(lines:u32,gain:u32)->Result<usize,&'static str>{
    sc3336::apply_linear(lines,gain)?;
    unsafe{receiver::resume_capture();}
    let result=(||{
        let mut last=0;
        let mut previous=None;
        for frame in 0..3 {
            let start=super::cpu::counter();
            loop {
                #[cfg(feature="runtime-board")]
                {
                    #[cfg(feature="usb-console")] super::usb::poll();
                    if super::runtime::interrupt_pending(){return Err("preview-interrupted");}}
                if super::cpu::counter().wrapping_sub(start)>24_000_000{return Err("preview-raw-timeout");}
                let status=receiver::status();
                // The first partial packet after re-arm is discarded; later errors fail.
                if frame==0 && status & receiver::FIFO_ERRORS!=0 {receiver::acknowledge(status);continue;}
                if let Some(buffer)=receiver::completed_buffer(status)?{
                    if previous==Some(buffer){return Err("preview-raw-sequence");}
                    previous=Some(buffer);last=buffer;receiver::acknowledge(status);break;
                }
                if super::cpu::counter().wrapping_sub(start)>24_000_000{return Err("preview-raw-timeout");}
            }
        }
        Ok(BUFFERS[last])
    })();
    receiver::stop();
    result
}

/// Leave the receiver running between preview requests. Only changes to
/// sensor controls require a new settling interval.
#[cfg(feature="full-pico-lcd")]
pub fn arm_stream_raw(lines: u32, gain: u32, first: bool) -> Result<u64, &'static str> {
    sc3336::apply_linear(lines, gain)?;
    if first { unsafe { receiver::resume_capture(); } }
    Ok(super::cpu::counter())
}

#[cfg(feature="isp-3a-test")]
pub fn finish_stream_raw(armed_at: Option<u64>, earliest: &mut Option<u64>) -> Result<usize, &'static str> {
    let start = super::cpu::counter();
    // Two frame ends can be sticky after a slow consumer. Never guess
    // which slot is newer. Also discard all frames during control settling.
    // The measured mode has a minimum 30 ms period. Reuse a single
    // pending end only if its oldest possible age is below 14 ms. The
    // remaining >=16 ms is reserved for ISP readout. Never infer the
    // end time from a late poll, which would accumulate timing error.
    const PERIOD: u64 = 30_000 * 24;
    const MAX_AGE: u64 = 14_000 * 24;
    let mut lower = earliest.take().map(|end| end.wrapping_add(PERIOD));
    if armed_at.is_some() { lower = None; }
    loop {
        #[cfg(feature="usb-console")]
        super::usb::poll();
        #[cfg(feature="runtime-board")]
        if super::runtime::interrupt_pending() { return Err("preview-interrupted"); }
        let now = super::cpu::counter();
        if now.wrapping_sub(start) > 24_000_000 { return Err("preview-raw-timeout"); }
        let status = receiver::status();
        if armed_at.is_some_and(|at| now.wrapping_sub(at) < 24 * 80_000) { continue; }
        if let Some(bound) = lower {
            if status & receiver::FRAME_END == 0 {
                receiver::completed_buffer(status)?;
                lower = Some(now.max(bound));
                continue;
            }
            if now.wrapping_sub(bound) < MAX_AGE {
                if let Some(buffer) = receiver::completed_buffer(status)? {
                    receiver::acknowledge(status);
                    *earliest = Some(bound);
                    return Ok(BUFFERS[buffer]);
                }
            }
        }
        receiver::acknowledge(status);
        lower = Some(now);
    }
}

#[cfg(feature="isp-3a-test")]
pub fn check_stream_raw() -> Result<(), &'static str> {
    // The next end releases the slot being read back to the receiver.
    // Discard the result if the ISP missed its ownership window.
    if receiver::completed_buffer(receiver::status())?.is_some() {
        return Err("preview-isp-overrun");
    }
    Ok(())
}
