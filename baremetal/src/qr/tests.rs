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
        assert_eq!(s.budget != 0, frame % 5 != 1);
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
fn reduced_luma_expands_after_one_miss_before_full_search() {
    let pixels: Vec<_> = (0..FULL).map(|p| (p / ROWS) as u8).collect();
    let mut state = State::default();
    let mut out = [0; LIMIT];
    for (n, (w, h, first, x, y)) in [
        (320, 240, 0, 80, 55),
        (176, 168, 31, 40, 31),
        (192, 168, 38, 0, 0),
        (320, 240, 0, 0, 0),
        (320, 240, 0, 80, 55),
    ]
    .into_iter()
    .enumerate()
    {
        let frame = n as u32 + 1;
        state.begin(frame, 128);
        let mut stats = Stats {
            frame,
            ..Default::default()
        };
        let result = stats.scan(
            &mut state,
            &pixels,
            WIDTH,
            128,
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
        state.finish(frame, 128, &result);
        assert_eq!(state.center.is_some(), x != 0);
    }
}

#[test]
fn motion_follows_absolute_hits_without_moving_the_trailing_edge() {
    let mut last = None;
    let mut area = REDUCED_FRAME;
    // A 64 px square. The third hit falls outside the ordinary 24 px
    // margin on both axes. Stop, turn around, then jitter in place.
    for (x, y, next) in [
        (64, 112, (40, 88, 112, 112)),
        (80, 96, (56, 56, 128, 128)),
        (112, 64, (88, 16, 136, 136)),
        (112, 64, (88, 40, 112, 112)),
        (96, 80, (56, 56, 128, 128)),
        (96, 81, (72, 57, 112, 112)),
    ] {
        let (dx, dy) = (x - area.x as i32, y - area.y as i32);
        assert!(dx >= 0 && dy >= 0);
        assert!(dx + 64 <= area.width as i32 && dy + 64 <= area.height as i32);
        let hit = Detection {
            xy: [dx, dy, dx + 64, dy, dx + 64, dy + 64, dx, dy + 64],
            ..Detection::default()
        };
        area = hit.window(area, true, &mut last);
        assert_eq!((area.x, area.y, area.width, area.height), next);
        assert!(area.reduced_len().is_some());
    }
}

#[test]
fn motion_clips_at_the_frame_and_resets_on_reacquisition() {
    let hit = Detection {
        xy: [208, 32, 272, 32, 272, 96, 208, 96],
        ..Detection::default()
    };
    let plain = hit.window(REDUCED_FRAME, true, &mut None);
    let mut state = State {
        previous: 7,
        budget: FAST_RETRIES,
        center: Some((216, 88, true)),
        ..State::default()
    };
    let moving = hit.window(REDUCED_FRAME, true, &mut state.center);
    assert_eq!(
        (moving.x, moving.y, moving.width, moving.height),
        (184, 0, 136, 120)
    );
    assert!(moving.reduced_len().is_some());
    state.finish(8, 128, &Ok(None));
    assert_eq!(state.center, None);
    assert_eq!(hit.window(REDUCED_FRAME, true, &mut state.center), plain);
    state.begin(10, 128);
    assert_eq!(state.center, None);
    state.center = Some((216, 88, false));
    assert_eq!(hit.window(REDUCED_FRAME, true, &mut state.center), plain);
}

#[test]
fn last_fast_retry_reanchors_luma_but_keeps_filtered_work_local() {
    let old = Window {
        x: 16,
        y: 24,
        width: 96,
        height: 80,
        inverted: 0,
    };
    let pixels = vec![128; FULL + 2 * HALF];
    let mut out = [0; LIMIT];
    for (local, gain) in [
        (None, BLUE_MIN_GAIN - 1),
        (None, BLUE_MIN_GAIN),
        (Some(Pair::Blue), LOW_LIGHT),
        (Some(Pair::Wide), LOW_LIGHT),
    ] {
        let mut state = State {
            reduced: old,
            budget: 1,
            local,
            ..Default::default()
        };
        let mut stats = Stats {
            frame: 3,
            ..Default::default()
        };
        let hit = stats.scan(
            &mut state,
            &pixels,
            WIDTH,
            gain,
            &mut out,
            |src, width, mode, _| {
                if local.is_none() && gain >= BLUE_MIN_GAIN {
                    assert_eq!((width, src.len(), mode), (96, 96 * 80, Mode::Fast));
                    return Ok(None);
                }
                if local.is_some() {
                    assert_eq!((width, src.len(), mode), (96, 96 * 80, Mode::Binary));
                    return Ok(None);
                }
                assert_eq!((width, src.len(), mode), (320, 320 * 240, Mode::Fast));
                let mut h = detect(1);
                h.detection.xy = [208, 80, 272, 80, 272, 144, 208, 144];
                Ok(Some(h))
            },
        );
        assert_eq!(stats.calls, 1);
        state.finish(3, gain, &hit);
        if gain < BLUE_MIN_GAIN {
            assert_eq!((state.reduced.x, state.reduced.y), (184, 56));
            assert_eq!(state.budget, FAST_RETRIES);
        } else {
            assert_eq!(state.budget, 0);
        }
    }
}

#[test]
fn reduced_edges_are_clipped_and_stale_windows_are_discarded() {
    let mut detection = Detection::default();
    detection.xy = [238, 140, 400, 140, 400, 300, 238, 300];
    let area = detection.window(REDUCED_FRAME, true, &mut None);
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
            assert!(s.searching.is_none());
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

#[test]
fn blue_contrast_uses_the_matching_cb_cell_and_clamps_without_touching_cr() {
    let mut uv = vec![0; 2 * HALF];
    for (n, pair) in uv.chunks_exact_mut(2).enumerate() {
        pair[0] = (n * 13 + n / 320) as u8;
        pair[1] = 4;
    }
    let original = uv.clone();
    for area in [
        REDUCED_FRAME,
        Window {
            x: 280,
            y: 200,
            width: 40,
            height: 40,
            inverted: 0,
        },
        Window {
            x: 8,
            y: 29,
            width: 192,
            height: 171,
            inverted: 0,
        },
    ] {
        let len = area.reduced_len().unwrap();
        for (high_gain, scale) in [(false, 4), (true, 2)] {
            let mut plane: Vec<_> = (0..len).map(|n| n as u8).collect();
            let mut scratch = [0; WIDTH];
            luma::blue_contrast(&uv, &mut plane, &mut scratch, area, high_gain);
            for (n, &p) in plane.iter().enumerate() {
                let x = area.x as usize + n % area.width as usize;
                let y = area.y as usize + n / area.width as usize;
                let delta = scale * (i32::from(uv[y * WIDTH + x * 2]) - 140);
                assert_eq!(p, (n as u8 as i32 + delta).clamp(0, 255) as u8);
            }
        }
    }
    assert_eq!(original, uv);
}

#[test]
fn color_fallback_is_live_only_confirmed_and_tracked() {
    let mut pixels = vec![100; FULL + 2 * HALF];
    for (i, pair) in pixels[FULL..].chunks_exact_mut(2).enumerate() {
        pair[0] = if i % 320 < 160 { 150 } else { 128 };
    }
    let original = pixels.clone();
    let mut state = State::default();
    let mut out = [0; LIMIT];
    let gain = 11 * 128;
    for frame in 1..=2 {
        state.begin(frame, gain);
        let mut stats = Stats {
            frame,
            ..Stats::default()
        };
        let mut calls = 0;
        let result = stats.scan(
            &mut state,
            &pixels,
            WIDTH,
            gain,
            &mut out,
            |src, w, mode, dest| {
                calls += 1;
                if frame == 1 && calls == 1 {
                    assert_eq!(mode, Mode::Fast);
                    assert!(src.iter().all(|&p| p == 100));
                    return Ok(None);
                }
                assert_eq!(mode, Mode::Binary);
                assert_eq!(w == 320, frame == 1);
                assert!(src.contains(&0) && src.contains(&255));
                dest[..3].copy_from_slice(b"yes");
                let mut h = detect(3);
                h.detection.xy = [120, 60, 200, 60, 200, 155, 120, 155];
                Ok(Some(h))
            },
        );
        state.finish(frame, gain, &result);
        assert_eq!(stats.complete(result, 0), 4);
        assert_eq!(stats.path, LOCAL);
        assert_eq!(stats.blue, 1);
        assert_eq!(state.local, Some(Pair::Blue));
        assert_eq!(calls, if frame == 1 { 3 } else { 2 });
    }
    for other in [BLUE_MIN_GAIN - 1, HIGH_GAIN] {
        let mut copy = state;
        copy.begin(3, other);
        assert_eq!(copy.local, None);
        assert_eq!(copy.budget, 0);
    }
    assert_eq!(pixels, original);
}

#[test]
fn blue_fallback_preserves_fast_hits_and_requires_a_matching_second_read() {
    for (frame, gain, has_uv, fast, expect_blue) in [
        (0, BLUE_MIN_GAIN, false, false, false),
        (1, BLUE_MIN_GAIN, false, false, false),
        (1, BLUE_MIN_GAIN - 1, true, false, false),
        (1, BLUE_MIN_GAIN, true, true, false),
        (1, BLUE_MIN_GAIN, true, false, true),
        (1, LOW_LIGHT - 1, true, false, true),
        (1, LOW_LIGHT, true, false, true),
        (1, LOW_LIGHT, false, false, false),
        (1, LOW_LIGHT, true, true, false),
        (1, HIGH_GAIN - 1, true, false, true),
        (1, HIGH_GAIN, true, false, false),
    ] {
        let mut state = State::default();
        let mut stats = Stats {
            frame,
            ..Stats::default()
        };
        let mut out = [0; LIMIT];
        let pixels = vec![140; FULL + if has_uv { 2 * HALF } else { 0 }];
        let mut binary = 0;
        let mut native = 0;
        let result = stats.scan(
            &mut state,
            &pixels,
            WIDTH,
            gain,
            &mut out,
            |src, w, mode, dest| match mode {
                Mode::Fast => Ok(fast.then_some(detect(3))),
                Mode::Binary => {
                    binary += 1;
                    dest[0] = binary;
                    Ok(Some(detect(1)))
                }
                Mode::Full => {
                    native += 1;
                    assert_eq!(w, WIDTH);
                    assert_eq!(src, &pixels[..FULL]);
                    Ok(None)
                }
                Mode::Global => panic!("unexpected confirmation of standard QR"),
            },
        );
        assert_eq!(stats.complete(result, 0), if fast { 4 } else { 0 });
        assert_eq!(stats.blue, u32::from(expect_blue));
        assert_eq!(
            binary,
            if expect_blue || (!fast && gain >= LOW_LIGHT) {
                2
            } else {
                0
            }
        );
        assert_eq!(native, u8::from(!fast));
        assert!(state.local.is_none());
    }
}

#[test]
fn bright_native_only_arrival_has_a_bounded_wait() {
    let mut state = State::default();
    let mut out = [0; LIMIT];
    let pixels: Vec<_> = (0..FULL)
        .map(|i| if i % 2 == 0 { 0 } else { 200 })
        .collect();
    let mut native = Vec::new();
    for frame in 1..=7 {
        state.begin(frame, 128);
        let mut stats = Stats {
            frame,
            ..Default::default()
        };
        let result = stats.scan(
            &mut state,
            &pixels,
            WIDTH,
            128,
            &mut out,
            |image, width, mode, _| {
                if width == WIDTH {
                    assert_eq!(mode, Mode::Full);
                    native.push(frame);
                    return Ok((frame > 1).then(|| detect(3)));
                }
                assert_eq!(mode, Mode::Fast);
                if frame <= 6 {
                    assert_eq!(width, 320);
                    assert_eq!(image[0], if matches!(frame, 2 | 4) { 100 } else { 0 });
                }
                Ok(None)
            },
        );
        state.finish(frame, 128, &result);
        if frame == 6 {
            assert!(state.searching.is_none());
            assert_eq!(stats.path, NATIVE);
        } else if frame == 7 {
            assert_eq!(stats.path, TRACKED);
        }
    }
    assert_eq!(native, [1, 6]);
}

#[test]
fn changes_in_search_band_force_an_exhaustive_retry() {
    for boundary in [BLUE_MIN_GAIN, LOW_LIGHT, HIGH_GAIN] {
        for (from, to) in [(boundary - 1, boundary), (boundary, boundary - 1)] {
            let mut state = State::default();
            state.finish(1, from, &Ok(None));
            state.begin(2, from);
            assert_eq!(state.budget, SEARCH_RETRIES);
            state.begin(2, to);
            assert_eq!(state.budget, 0);
            assert!(state.searching.is_none());
        }
    }
}

#[test]
fn dim_color_search_retries_once_and_tracks_only_after_confirmation() {
    let pixels = vec![128; FULL + 2 * HALF];
    let mut state = State::default();
    let mut out = [0; LIMIT];
    for frame in 1..=4 {
        state.begin(frame, LOW_LIGHT);
        let mut stats = Stats {
            frame,
            ..Default::default()
        };
        let result = stats.scan(
            &mut state,
            &pixels,
            WIDTH,
            LOW_LIGHT,
            &mut out,
            |_, _, mode, dest| {
                if frame < 3 {
                    return Ok(None);
                }
                assert_eq!(mode, Mode::Binary);
                dest[..3].copy_from_slice(b"yes");
                Ok(Some(detect(3)))
            },
        );
        state.finish(frame, LOW_LIGHT, &result);
        assert_eq!(stats.blue, u32::from(frame == 1 || frame >= 3));
        if frame >= 3 {
            assert_eq!(stats.calls, 2);
            assert_eq!(state.local, Some(Pair::Blue));
            assert!(state.searching.is_none());
        }
    }
}

#[test]
fn new_detail_advances_native_reacquisition_without_advancing_repeat_misses() {
    let mut state = State::default();
    let mut pixels = vec![220; FULL];
    let mut out = [0; LIMIT];
    let mut native = Vec::new();
    for frame in 1..=8 {
        if frame == 2 {
            for y in 160..240 {
                for x in 280..360 {
                    if (x / 4 + y / 4) % 2 == 0 {
                        pixels[y * WIDTH + x] = 20;
                    }
                }
            }
        }
        state.begin(frame, 128);
        let mut stats = Stats {
            frame,
            ..Default::default()
        };
        let result = stats.scan(
            &mut state,
            &pixels,
            WIDTH,
            128,
            &mut out,
            |_, width, _, _| {
                if width == WIDTH {
                    native.push(frame);
                }
                Ok(None)
            },
        );
        state.finish(frame, 128, &result);
    }
    assert_eq!(native, [1, 2, 7]);
    state.begin(10, 128);
    assert_eq!(state.edges, 0);
}
