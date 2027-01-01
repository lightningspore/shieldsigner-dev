// SPDX-License-Identifier: MIT
use super::*;

fn detect(len: usize) -> Hit {
    Hit {
        len,
        detection: Detection {
            xy: [120, 60, 380, 60, 380, 320, 120, 320],
            inverted: 1,
            format: 1,
        },
    }
}

#[test]
fn search_and_tracking_budgets() {
    let mut s = State::default();
    for frame in 1..=120 {
        s.begin(frame, LOW_LIGHT);
        assert_eq!(s.budget != 0, frame % 5 != 1);
        s.finish(frame, LOW_LIGHT, &Ok(None));
    }
    for frame in 121..=180 {
        s.begin(frame, LOW_LIGHT - 1);
        assert_eq!(s.budget, 0);
        s.finish(frame, LOW_LIGHT - 1, &Ok(None));
    }
    s.finish(181, LOW_LIGHT, &Ok(None));
    s.begin(182, LOW_LIGHT - 1);
    assert_eq!(s.budget, 0);
    s.finish(182, LOW_LIGHT, &Ok(Some(detect(7))));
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
        local: Some(Pair::Original),
        ..Default::default()
    };
    let mut stats = Stats::default();
    let mut out = [0; LIMIT];
    let mut pixels = vec![255; FULL];
    pixels[1] = 0;
    let result = stats
        .scan(
            &mut s,
            &pixels,
            WIDTH,
            LOW_LIGHT,
            &mut out,
            |src, w, mode, _| {
                if mode == Mode::Fast {
                    assert_eq!(w, 320);
                    assert_eq!(src[0], 255);
                    return Ok(None);
                }
                assert_eq!(mode, Mode::Full);
                assert_eq!(src, pixels);
                Ok(Some(detect(0)))
            },
        )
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
    assert_eq!(stats.format, 1);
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
            assert_eq!(s.local, Some(Pair::Original));
        } else {
            assert_eq!(stats.path, NATIVE);
            assert_eq!(&out[..result.len], &[7]);
            assert_eq!(s.local, None);
        }
    }
}

#[test]
fn failed_confirmation_on_fast_frame_does_not_return_the_first_payload() {
    let mut s = State {
        budget: 1,
        local: Some(Pair::Original),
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

#[test]
fn reduced_hits_follow_motion_then_expand_after_two_misses() {
    let pixels: Vec<_> = (0..FULL).map(|p| (p / ROWS) as u8).collect();
    let mut state = State::default();
    let mut out = [0; LIMIT];
    for (n, (w, h, first, x, y)) in [
        (320, 240, 0, 80, 55),
        (176, 168, 31, 40, 31),
        (176, 168, 38, 0, 0),
        (176, 168, 38, 0, 0),
        (320, 240, 0, 80, 55),
    ]
    .into_iter()
    .enumerate()
    {
        let frame = n as u32 + 1;
        state.begin(frame, 2048);
        let mut stats = Stats {
            frame,
            ..Default::default()
        };
        let result = stats.scan(
            &mut state,
            &pixels,
            WIDTH,
            2048,
            &mut out,
            |src, width, mode, _| {
                assert_eq!(mode, Mode::Fast);
                assert_eq!((width, src.len(), src[0]), (w, w * h, first));
                if x == 0 {
                    return Ok(None);
                }
                let mut hit = detect(1);
                hit.detection.xy = [x, y, x + 124, y, x + 124, y + 120, x, y + 120];
                Ok(Some(hit))
            },
        );
        assert_eq!(stats.calls, 1);
        assert_eq!(stats.path, REDUCED);
        state.finish(frame, 2048, &result);
    }
}

#[test]
fn reduced_edges_are_clipped_and_stale_windows_are_discarded() {
    let mut detection = Detection::default();
    detection.xy = [238, 140, 400, 140, 400, 300, 238, 300];
    let area = detection.window(REDUCED_FRAME, true);
    assert_eq!(
        area,
        Window {
            x: 208,
            y: 116,
            width: 112,
            height: 124,
            inverted: 0
        }
    );
    let mut state = State {
        previous: 10,
        reduced: area,
        budget: 2,
        ..Default::default()
    };
    state.begin(12, 128);
    assert_eq!(state.reduced, Window::default());
    assert!(Window {
        inverted: 1,
        ..area
    }
    .reduced_len()
    .is_none());
}

#[test]
fn dim_search_rotates_methods_then_tracks_only_a_confirmed_pair() {
    let pixels: Vec<_> = (0..FULL).map(|p| p as u8).collect();
    let mut s = State::default();
    let mut out = [0; LIMIT];
    let mut reads = Vec::new();
    for f in 1..=8 {
        s.begin(f, LOW_LIGHT);
        let mut stats = Stats {
            frame: f,
            ..Default::default()
        };
        let hit = stats.scan(
            &mut s,
            &pixels,
            WIDTH,
            LOW_LIGHT,
            &mut out,
            |src, w, mode, dst| {
                reads.push((f, mode));
                if f >= 7 {
                    assert_eq!(mode, Mode::Binary);
                    if f == 8 {
                        assert!(w < 320 && src.len() < HALF);
                    }
                    let mut h = detect(3);
                    h.detection.xy = [64, 64, 196, 64, 196, 196, 64, 196];
                    h.detection.format = 1;
                    h.detection.inverted = 0;
                    dst[..3].copy_from_slice(b"yes");
                    Ok(Some(h))
                } else {
                    Ok(None)
                }
            },
        );
        s.finish(f, LOW_LIGHT, &hit);
        if f == 1 || f == 6 {
            assert_eq!(stats.calls, 3);
        }
        if f == 7 || f == 8 {
            assert_eq!(s.local, Some(Pair::Wide));
            assert_eq!(stats.calls, 2);
            assert!(!s.searching);
            assert_eq!(stats.path, LOCAL);
            assert_eq!(&out[..3], b"yes");
        }
    }
    use Mode::*;
    assert_eq!(
        reads,
        vec![
            (1, Fast),
            (1, Binary),
            (1, Full),
            (2, Binary),
            (3, Fast),
            (4, Binary),
            (5, Fast),
            (6, Fast),
            (6, Binary),
            (6, Full),
            (7, Binary),
            (7, Binary),
            (8, Binary),
            (8, Binary)
        ]
    );
}

#[test]
fn live_micro_candidates_need_independent_format_and_byte_agreement() {
    for family in [2, 3] {
        for (other, payload, accept) in [
            (family, b"same".as_slice(), true),
            (family, b"diff", false),
            (family, b"sam", false),
            (1, b"same", false),
            (0, b"", false),
        ] {
            let mut s = State::default();
            let mut stats = Stats {
                frame: 1,
                ..Default::default()
            };
            let mut out = [0; LIMIT];
            let result = stats.scan(
                &mut s,
                &vec![110; FULL],
                WIDTH,
                128,
                &mut out,
                |src, width, mode, dst| {
                    if mode == Mode::Fast {
                        return Ok(None);
                    }
                    assert_eq!(width, WIDTH);
                    assert_eq!(src.len(), FULL);
                    let (fmt, bytes) = if mode == Mode::Full {
                        (family, b"same".as_slice())
                    } else {
                        assert_eq!(mode, Mode::Global);
                        if other == 0 {
                            return Ok(None);
                        }
                        (other, payload)
                    };
                    let mut h = detect(bytes.len());
                    h.detection.format = fmt;
                    dst[..bytes.len()].copy_from_slice(bytes);
                    Ok(Some(h))
                },
            );
            assert_eq!(stats.complete(result, 0), if accept { 5 } else { 0 });
            assert_eq!(stats.rejected, u32::from(!accept));
            assert_eq!(stats.calls, 3);
            assert_eq!(stats.format, if accept { family } else { 0 });
            assert_eq!(s.window.width != 0, accept);
        }
    }
}

#[test]
fn generic_micro_read_and_standard_live_hit_keep_one_call() {
    for (frame, family) in [(0, 2), (0, 3), (1, 1)] {
        let mut stats = Stats {
            frame,
            ..Default::default()
        };
        let mut s = State::default();
        let result = stats.scan(
            &mut s,
            &vec![60; FULL],
            WIDTH,
            128,
            &mut [0; LIMIT],
            |_, _, mode, _| {
                assert_eq!(mode, Mode::Fast);
                let mut h = detect(0);
                h.detection.format = family;
                Ok(Some(h))
            },
        );
        assert_eq!(stats.complete(result, 0), 1);
        assert_eq!((stats.calls, stats.format, stats.rejected), (1, family, 0));
    }
}
