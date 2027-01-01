// SPDX-License-Identifier: MIT
use super::*;

fn detect(len: usize) -> Hit {
    Hit {
        len,
        detection: Detection {
            xy: [120, 60, 380, 60, 380, 320, 120, 320],
            inverted: 1,
            format: 2,
        },
    }
}

#[test]
fn search_and_tracking_budgets() {
    let mut s = State::default();
    for frame in 1..=120 {
        s.begin(frame, 8192);
        assert_eq!(s.budget != 0, frame % 3 != 1);
        s.finish(frame, 8192, &Ok(None));
    }
    for frame in 121..=180 {
        s.begin(frame, 8191);
        assert_eq!(s.budget, 0);
        s.finish(frame, 8191, &Ok(None));
    }
    s.finish(181, 8192, &Ok(None));
    s.begin(182, 8191);
    assert_eq!(s.budget, 0);
    s.finish(182, 8192, &Ok(Some(detect(7))));
    for n in 183..185 {
        s.begin(n, 128);
        assert_ne!(s.budget, 0);
        s.finish(n, 128, &Ok(None));
    }
    assert_eq!(s.budget, 0);
    for next in [0, 1, 10, 12] {
        s.finish(10, 128, &Ok(Some(detect(7))));
        s.begin(next, 128);
        assert_eq!(s.budget, 0);
    }
    s.finish(10, 128, &Ok(Some(detect(7))));
    s.finish(11, 128, &Err(-1));
    assert_eq!(s.budget, 0);
}

#[test]
fn generic_calls_ignore_live_state_and_use_original_image() {
    let mut s = State {
        budget: 2,
        local: true,
        ..Default::default()
    };
    let mut stats = Stats::default();
    let mut out = [0; LIMIT];
    let mut pixels = vec![255; FULL];
    pixels[1] = 0;
    let result = stats
        .scan(&mut s, &pixels, WIDTH, 8192, &mut out, |src, w, mode, _| {
            if mode == Mode::Fast {
                assert_eq!(w, 320);
                assert_eq!(src[0], 255);
                return Ok(None);
            }
            assert_eq!(mode, Mode::Full);
            assert_eq!(src, pixels);
            Ok(Some(detect(0)))
        })
        .unwrap()
        .unwrap();
    assert_eq!(result.len, 0);
    assert_eq!(stats.calls, 2);
    assert_eq!(stats.path, NATIVE);
    let mut direct = Stats::default();
    direct
        .scan(&mut s, &[0; 100], 10, 0, &mut out, |src, w, mode, _| {
            assert_eq!((src.len(), w, mode), (100, 10, Mode::Full));
            Ok(None)
        })
        .unwrap();
    assert_eq!(direct.calls, 1);
}

#[test]
fn native_inverted_hit_tracks_absolute_coordinates() {
    let mut state = State::default();
    let mut stats = Stats {
        frame: 1,
        ..Default::default()
    };
    let mut out = [0; LIMIT];
    let pixels = vec![17; FULL];
    let result = stats.scan(
        &mut state,
        &pixels,
        WIDTH,
        128,
        &mut out,
        |_, _, mode, _| Ok((mode == Mode::Full).then_some(detect(12))),
    );
    state.finish(1, 128, &result);
    assert_eq!(
        state.window,
        Window {
            x: 88,
            y: 34,
            width: 320,
            height: 312,
            inverted: 1
        }
    );
    state.begin(2, 128);
    let mut stats = Stats {
        frame: 2,
        ..Default::default()
    };
    let result = stats.scan(
        &mut state,
        &pixels,
        WIDTH,
        128,
        &mut out,
        |src, w, mode, _| {
            assert_eq!((src.len(), w, mode), (320 * 312, 320, Mode::Fast));
            assert!(src.iter().all(|&v| v == 238));
            Ok(Some(detect(6)))
        },
    );
    assert_eq!(stats.complete(result, 0), 7);
    assert_eq!(stats.format, 2);
    assert_eq!(stats.total_ticks, 0);
    assert_eq!((stats.path, stats.calls, stats.inverted), (TRACKED, 1, 1));
    // The translated left edge is 208. A 25-pixel margin rounds 183 down to 176.
    assert_eq!(state.window.x, 176);
    assert_eq!(state.window.inverted, 1);
    assert!(pixels.iter().all(|&v| v == 17));
}

#[test]
fn require_exact_agreement_or_full_fallback() {
    for second in [b"abc".as_slice(), b"a", b"abd", b""] {
        let mut s = State::default();
        let mut stats = Stats {
            frame: 1,
            ..Default::default()
        };
        let mut out = [0; LIMIT];
        let mut n = 0;
        let result = stats
            .scan(
                &mut s,
                &vec![90; FULL],
                WIDTH,
                6144,
                &mut out,
                |src, _, mode, dest| {
                    n += 1;
                    if mode == Mode::Fast {
                        return Ok(None);
                    }
                    if mode == Mode::Full {
                        dest[0] = 7;
                        return Ok(Some(detect(1)));
                    }
                    assert!(src.iter().all(|&p| p == 0 || p == 255));
                    let bytes = if n == 2 { b"abc".as_slice() } else { second };
                    if bytes.is_empty() {
                        return Ok(None);
                    }
                    dest[..bytes.len()].copy_from_slice(bytes);
                    Ok(Some(detect(bytes.len())))
                },
            )
            .unwrap()
            .unwrap();
        if second == b"abc" {
            assert_eq!(stats.path, LOCAL);
            assert_eq!(&out[..result.len], second);
            assert!(s.local);
        } else {
            assert_eq!(stats.path, NATIVE);
            assert_eq!(&out[..result.len], &[7]);
            assert!(!s.local);
        }
    }
}

#[test]
fn failed_confirmation_on_fast_frame_does_not_return_the_first_payload() {
    let mut s = State {
        budget: 1,
        local: true,
        ..Default::default()
    };
    let mut stats = Stats {
        frame: 5,
        ..Default::default()
    };
    let mut n = 0;
    let mut out = [0; LIMIT];
    let result = stats.scan(
        &mut s,
        &vec![0; FULL],
        WIDTH,
        6144,
        &mut out,
        |_, _, mode, _| {
            assert_eq!(mode, Mode::Binary);
            n += 1;
            Ok((n == 1).then_some(detect(1)))
        },
    );
    assert!(matches!(result, Ok(None)));
    assert_eq!(stats.calls, 2);
    let result = stats.scan(
        &mut s,
        &vec![0; FULL],
        WIDTH,
        6144,
        &mut out,
        |_, _, _, _| Err(-2),
    );
    assert!(matches!(result, Err(-2)));
}
