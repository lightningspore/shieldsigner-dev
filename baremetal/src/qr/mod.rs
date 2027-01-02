// SPDX-License-Identifier: MIT
//! One foreground caller. The ISR never reads, resets or advances this state.
//! Only geometry, scheduling and numeric diagnostics survive a call.
extern crate alloc;

#[cfg(test)]
#[path = "../isp_copy.rs"]
mod isp_copy;
mod luma;
use self::alloc::vec::Vec;
use luma::{Window, FULL, HALF, HEIGHT, REDUCED_FRAME, ROWS, WIDTH};

const LIMIT: usize = 8192;
const _: () = assert!(3 * HALF + WIDTH + LIMIT <= FULL);
const FAST_RETRIES: u8 = 2;
const SEARCH_RETRIES: u8 = 4;
const LOW_LIGHT: u32 = 24 * 128;
const BLUE_MIN_GAIN: u32 = 6 * 128;
const HIGH_GAIN: u32 = 48 * 128;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Search {
    Bright,
    Color,
    Dim,
    Dark,
}
impl Search {
    fn for_gain(gain: u32) -> Self {
        if gain < BLUE_MIN_GAIN {
            Self::Bright
        } else if gain < LOW_LIGHT {
            Self::Color
        } else if gain < HIGH_GAIN {
            Self::Dim
        } else {
            Self::Dark
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Pair {
    Blue,
    Fine,
    Wide,
    Original,
}

impl Pair {
    // Radii and signed biases. Both observations must agree on one frame.
    fn thresholds(self) -> [(usize, i8); 2] {
        match self {
            Self::Blue | Self::Fine => [(7, -1), (8, 0)],
            Self::Wide => [(9, -1), (10, 0)],
            Self::Original => [(9, 0), (10, 1)],
        }
    }
}

#[repr(u32)]
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Mode {
    Full = 0,
    Fast = 1,
    Binary = 2,
    Global = 3,
}

#[derive(Clone, Copy, Default)]
#[repr(C)]
struct Detection {
    xy: [i32; 8],
    inverted: u32,
    format: u32,
}

const _: () = assert!(core::mem::size_of::<Detection>() == 40);

// Absolute center in the native or reduced plane, before margin and alignment.
type Center = (u32, u32, bool);

impl Detection {
    fn window(self, area: Window, reduced: bool, last: &mut Option<Center>) -> Window {
        // ZXing returns corners relative to the supplied crop. Keep all
        // four inside the sensor plane and align the next DMA reads.
        let (mut left, mut top, mut right, mut bottom) = (WIDTH as u32, HEIGHT as u32, 0, 0);
        for xy in self.xy.chunks_exact(2) {
            let x = area.x + xy[0].clamp(0, area.width as i32) as u32;
            let y = area.y + xy[1].clamp(0, area.height as i32) as u32;
            left = left.min(x);
            top = top.min(y);
            right = right.max(x);
            bottom = bottom.max(y);
        }
        let margin = 24.max((right - left).max(bottom - top) / 10);
        let (w, h) = if reduced {
            (REDUCED_FRAME.width, REDUCED_FRAME.height)
        } else {
            (WIDTH as u32, HEIGHT as u32)
        };
        // Cover the last position and one more step in the direction of travel.
        // Ignore small jitter and never add more than one margin per axis.
        let center = ((left + right) / 2, (top + bottom) / 2, reduced);
        let (cx, cy, _) = center;
        let (px, py, _) = last
            .replace(center)
            .filter(|&(_, _, was_reduced)| was_reduced == reduced)
            .unwrap_or(center);
        let pad = |from: u32, to: u32| {
            let step = to.saturating_sub(from).min(margin);
            if step < margin / 2 {
                margin
            } else {
                margin + step
            }
        };
        let x = left.saturating_sub(pad(cx, px)) & !7;
        let y = top.saturating_sub(pad(cy, py));
        Window {
            x,
            y,
            width: ((right + pad(px, cx) + 7).min(w) & !7) - x,
            height: (bottom + pad(py, cy)).min(h) - y,
            inverted: area.inverted,
        }
    }
}

#[derive(Clone, Copy)]
struct Hit {
    len: usize,
    detection: Detection,
}
type Result = core::result::Result<Option<Hit>, i32>;

#[cfg(not(test))]
fn zxing(image: &[u8], width: usize, mode: Mode, out: &mut [u8]) -> Result {
    extern "C" {
        fn bm_zxing_read(
            image: *const u8,
            width: u32,
            height: u32,
            mode: u32,
            out: *mut u8,
            capacity: u32,
            detection: *mut Detection,
        ) -> i32;
    }
    if width == 0 || !image.len().is_multiple_of(width) {
        return Err(-1);
    }
    let mut detection = Detection::default();
    // All buffers are live, disjoint and bounded by the caller. The C++
    // adapter reads exactly width*height bytes and checks the output limit.
    let n = unsafe {
        bm_zxing_read(
            image.as_ptr(),
            width as u32,
            (image.len() / width) as u32,
            mode as u32,
            out.as_mut_ptr(),
            out.len() as u32,
            &mut detection,
        )
    };
    match n {
        0 => Ok(None),
        n if n < 0 => Err(n),
        n if n as usize > out.len() + 1 => Err(-2),
        _ => Ok(Some(Hit {
            len: n as usize - 1,
            detection,
        })),
    }
}

// Allocate fallibly and initialize only the portion a reader needs. The
// largest plane, alternate binary output, second payload and row staging
// share one allocation. Destroy it on every return, including a reader error.
struct Scratch(Vec<u64>);
impl Scratch {
    fn new(capacity: usize) -> core::result::Result<Self, i32> {
        let mut words = Vec::new();
        words
            .try_reserve_exact(capacity.div_ceil(8))
            .map_err(|_| -1)?;
        Ok(Self(words))
    }
    fn bytes(&mut self, size: usize) -> &mut [u8] {
        assert!(size <= FULL);
        let words = size.div_ceil(8);
        assert!(words <= self.0.capacity());
        if words > self.0.len() {
            self.0.resize(words, 0);
        }
        // The initialized prefix contains at least size bytes and its
        // mutable borrow is exclusive. Every u64 bit pattern is valid.
        unsafe { core::slice::from_raw_parts_mut(self.0.as_mut_ptr().cast(), size) }
    }
}
impl Drop for Scratch {
    fn drop(&mut self) {
        for word in &mut self.0 {
            unsafe { core::ptr::write_volatile(word, 0) };
        }
    }
}

#[derive(Clone, Copy, Debug, Default)]
struct State {
    previous: u32,
    edges: u32,
    budget: u8,
    searching: Option<Search>,
    local: Option<Pair>,
    center: Option<Center>,
    window: Window,
    reduced: Window,
}
impl State {
    // A small QR can enter an empty scene without being readable at
    // half resolution. Keep only a count from one pair per 4x4 cell.
    // A jump can bring the native attempt forward, never suppress it.
    fn new_detail(&mut self, plane: &[u8]) -> bool {
        let mut edges = 0u32;
        for row in plane.chunks_exact(WIDTH / 2).step_by(4) {
            for cell in row.chunks_exact(4) {
                edges += u32::from(cell[0].abs_diff(cell[2]) >= 32);
            }
        }
        let old = self.edges;
        self.edges = edges;
        edges > old + (old / 2).max(16)
    }

    fn begin(&mut self, frame: u32, gain: u32) {
        if frame <= 1
            || frame != self.previous.wrapping_add(1)
            || self
                .searching
                .is_some_and(|band| band != Search::for_gain(gain))
            || (self.local == Some(Pair::Blue) && !(BLUE_MIN_GAIN..HIGH_GAIN).contains(&gain))
        {
            *self = Self::default();
        }
    }
    fn quick_pair(&self) -> Option<Pair> {
        // After an exhaustive miss, alternate transformed and ordinary
        // reduced attempts. A hit selects its method for the next frames.
        match (self.searching, self.budget) {
            (None, _) => self.local,
            (Some(Search::Color), 4 | 2) | (Some(Search::Dim), 3) => Some(Pair::Blue),
            (Some(Search::Dim | Search::Dark), 4) => Some(Pair::Wide),
            (Some(Search::Dim | Search::Dark), 2) => Some(Pair::Fine),
            _ => None,
        }
    }

    fn finish(&mut self, frame: u32, gain: u32, result: &Result) {
        self.previous = frame;
        if frame == 0 || result.is_err() {
            *self = Self::default();
        } else if matches!(result, Ok(Some(_))) {
            self.budget = FAST_RETRIES;
            self.searching = None;
            self.edges = 0;
        } else if self.budget > 0 {
            self.center = None;
            self.budget -= 1;
            if self.budget == 0 {
                *self = Self::default();
            }
        } else {
            self.budget = SEARCH_RETRIES;
            self.searching = Some(Search::for_gain(gain));
        }
    }
}

#[derive(Clone, Copy, Default)]
struct Stats {
    frame: u32,
    path: u32,
    readers: u32,
    calls: u32,
    format: u32,
    inverted: u32,
    read_ticks: u32,
    total_ticks: u32,
    rejected: u32,
    blue: u32,
}
#[inline]
fn ticks() -> u32 {
    #[cfg(all(target_arch = "arm", not(test)))]
    {
        crate::cpu::counter() as u32
    }
    #[cfg(not(all(target_arch = "arm", not(test))))]
    {
        0
    }
}

const REDUCED: u32 = 1;
const TRACKED: u32 = 2;
const LOCAL: u32 = 3;
const NATIVE: u32 = 4;

impl Stats {
    fn complete(&mut self, result: Result, start: u32) -> i32 {
        self.total_ticks = ticks().wrapping_sub(start);
        match result {
            Ok(Some(h)) => {
                self.format = h.detection.format;
                self.inverted |= h.detection.inverted;
                h.len as i32 + 1
            }
            Ok(None) => {
                self.path = 0;
                0
            }
            Err(e) => e,
        }
    }

    fn scan(
        &mut self,
        state: &mut State,
        image: &[u8],
        width: usize,
        gain: u32,
        out: &mut [u8],
        mut reader: impl FnMut(&[u8], usize, Mode, &mut [u8]) -> Result,
    ) -> Result {
        let live = self.frame != 0;
        let mut read = |path, src: &[u8], w, mode, dest: &mut [u8]| {
            self.path = path;
            self.readers |= 1 << (path - 1);
            self.calls += 1;
            let start = ticks();
            let result = reader(src, w, mode, dest);
            self.read_ticks += ticks().wrapping_sub(start);
            // A moving standard UR target once produced a spurious Micro
            // QR in a native search. For live Micro/rMQR only, require the
            // same symbology and exact bytes with a different binarizer.
            // Generic callers retain the full upstream format support.
            let Some(hit) = result? else { return Ok(None) };
            if live && matches!(hit.detection.format, 2 | 3) {
                let mut check = Scratch::new(LIMIT)?;
                let other = check.bytes(LIMIT);
                self.calls += 1;
                let start = ticks();
                let second = reader(src, w, Mode::Global, other);
                self.read_ticks += ticks().wrapping_sub(start);
                if !second?.is_some_and(|h| {
                    h.detection.format == hit.detection.format
                        && h.len == hit.len
                        && other[..h.len] == dest[..hit.len]
                }) {
                    self.rejected += 1;
                    return Ok(None);
                }
            }
            Ok(Some(hit))
        };
        let (image, uv) = if live && width == WIDTH && image.len() == FULL + 2 * HALF {
            image.split_at(FULL)
        } else {
            (image, &[][..])
        };
        if image.len() != FULL || width != WIDTH {
            return read(NATIVE, image, width, Mode::Full, out);
        }

        let quick = live && state.budget > 0;
        let mut scratch = Scratch::new(FULL)?;
        let window = state.window;
        if quick && window.width != 0 {
            let size = window.width as usize * window.height as usize;
            let data = scratch.bytes(size);
            if luma::crop(image, data, window) {
                let hit = read(TRACKED, data, window.width as usize, Mode::Fast, out)?;
                if let Some(h) = hit {
                    state.window = h.detection.window(window, false, &mut state.center);
                    self.inverted = window.inverted;
                }
                return Ok(hit);
            }
        }
        // After one bright luma miss, spend the last fast attempt on
        // the entire reduced image. A moving symbol may already be outside
        // the crop. Keep the costlier two-read filters on their small area.
        let widen = state.budget == 1 && gain < BLUE_MIN_GAIN && state.local.is_none();
        let area = if quick && !widen && state.reduced.reduced_len().is_some() {
            state.reduced
        } else {
            REDUCED_FRAME
        };
        let size = area.reduced_len().unwrap();
        let data = scratch.bytes(size + if live { ROWS } else { 0 });
        let blue = !uv.is_empty() && (BLUE_MIN_GAIN..HIGH_GAIN).contains(&gain);
        let noisy = live && gain >= LOW_LIGHT;
        let retry = if quick {
            state.quick_pair().filter(|pair| match pair {
                Pair::Blue => blue,
                _ => noisy,
            })
        } else {
            None
        };
        let bin = live
            && (gain >= 16 * 128
                || retry == Some(Pair::Blue)
                || (state.searching == Some(Search::Bright) && state.budget % 2 == 0));
        luma::reduce(image, data, bin, live, area);
        let w = area.width as usize;
        if retry.is_none() {
            let hit = read(REDUCED, &data[..size], w, Mode::Fast, out)?;
            if live {
                if let Some(h) = hit {
                    state.reduced = h.detection.window(area, true, &mut state.center);
                    state.local = None;
                }
            }
            if hit.is_some() {
                return Ok(hit);
            }
            if live && gain < BLUE_MIN_GAIN && (!quick || state.searching == Some(Search::Bright)) {
                if state.new_detail(&data[..size]) {
                    state.budget = 0;
                }
            }
            if quick && state.budget > 0 {
                return Ok(None);
            }
        }

        if noisy || blue {
            // Never accept a lone result from a transformed plane.
            // Keep the source and both reads separate until they agree.
            let pair = retry.unwrap_or(if blue {
                Pair::Blue
            } else if gain >= HIGH_GAIN {
                Pair::Original
            } else {
                Pair::Fine
            });
            let [(r1, b1), (r2, b2)] = pair.thresholds();
            let blur = pair != Pair::Original;
            let extra = if blur { size } else { 0 };
            let data = scratch.bytes(2 * size + extra + WIDTH + LIMIT);
            if pair == Pair::Blue {
                self.blue = 1;
                if !bin {
                    luma::reduce(image, data, true, true, area);
                }
                let (plane, row) = data.split_at_mut(size);
                luma::blue_contrast(uv, plane, row, area, noisy);
            }
            let (input, rest) = data.split_at_mut(size);
            let (smoothed, rest) = rest.split_at_mut(extra);
            let input: &[u8] = if blur {
                luma::smooth(input, smoothed, w);
                smoothed
            } else {
                input
            };
            let (binary, second) = rest.split_at_mut(size + WIDTH);
            luma::threshold(input, binary, w, r1, b1);
            if let Some(a) = read(LOCAL, &binary[..size], w, Mode::Binary, out)? {
                luma::threshold(input, binary, w, r2, b2);
                if let Some(b) = read(LOCAL, &binary[..size], w, Mode::Binary, second)? {
                    if a.len == b.len && out[..a.len] == second[..b.len] {
                        state.local = Some(pair);
                        state.reduced = a.detection.window(area, true, &mut state.center);
                        return Ok(Some(a));
                    }
                }
            }
            if quick {
                return Ok(None);
            }
        }

        let all = Window {
            width: WIDTH as u32,
            height: HEIGHT as u32,
            ..Window::default()
        };
        let data = scratch.bytes(FULL);
        if !live || !luma::crop(image, data, all) {
            data.copy_from_slice(image);
        }
        let hit = read(NATIVE, data, WIDTH, Mode::Full, out)?;
        if live {
            if let Some(h) = hit {
                state.window = h.detection.window(
                    Window {
                        inverted: h.detection.inverted,
                        ..all
                    },
                    false,
                    &mut state.center,
                );
            }
        }
        Ok(hit)
    }
}

#[cfg(not(test))]
mod api {
    use super::*;

    // Single non-reentrant foreground MicroPython interpreter. Copy state
    // in and out by value. No references are held across foreign calls.
    static mut STATE: Option<State> = None;
    static mut LAST: Option<Stats> = None;

    #[no_mangle]
    pub extern "C" fn bm_qr_preview_reset() {
        unsafe {
            STATE = None;
            LAST = None;
        }
    }

    #[no_mangle]
    pub extern "C" fn bm_qr_stat(field: u32) -> i32 {
        let Some(m) = (unsafe { LAST }) else {
            return -1;
        };
        match field {
            0 => m.frame as i32,
            1 => m.path as i32,
            2 => m.readers as i32,
            3 => m.calls as i32,
            4 => m.format as i32,
            5 => m.inverted as i32,
            6 => (m.read_ticks / 24) as i32,
            7 => (m.total_ticks / 24) as i32,
            8 => m.rejected as i32,
            9 => m.blue as i32,
            _ => -1,
        }
    }

    // A frame ID identifies the complete, stable NV12 camera allocation.
    // Generic inputs always end at the last luma byte.
    #[no_mangle]
    pub unsafe extern "C" fn bm_qr_decode(
        image: *const u8,
        w: u32,
        h: u32,
        out: *mut u8,
        capacity: u32,
        frame: u32,
        gain: u32,
        bytes: u32,
    ) -> i32 {
        if image.is_null()
            || out.is_null()
            || w == 0
            || h == 0
            || w > WIDTH as u32
            || h > HEIGHT as u32
            || capacity as usize > LIMIT
            || (frame > 0 && w * h != FULL as u32)
            || bytes != w * h + if frame != 0 { (2 * HALF) as u32 } else { 0 }
        {
            bm_qr_preview_reset();
            return -1;
        }
        let src = core::slice::from_raw_parts(image, bytes as usize);
        let dst = core::slice::from_raw_parts_mut(out, capacity as usize);
        let mut state = STATE.unwrap_or_default();
        let mut stats = Stats {
            frame,
            ..Stats::default()
        };
        state.begin(frame, gain);
        let start = ticks();
        let result = stats.scan(&mut state, src, w as usize, gain, dst, zxing);
        state.finish(frame, gain, &result);
        STATE = Some(state);
        let count = stats.complete(result, start);
        LAST = (frame != 0 && count >= 0).then_some(stats);
        count
    }
}

#[cfg(test)]
mod tests;
