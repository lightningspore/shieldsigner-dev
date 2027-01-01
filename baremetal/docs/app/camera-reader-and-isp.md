# Full Pico QR reader and ISP experiments

## Daytime baseline on 2027-01-01

One reworked Full Pico, SC3336, public fixtures, RAM only. The testbed and
probe protocol are in [camera performance](camera-performance.md). Gray is
a requested panel value, not illuminance. This session had a different
ambient background from the earlier measurements. The previous firmware
(`5acc87f4`) still read the bright address in 240 ms, but read the address
at 16 on 0/80 frames, compared with 68/84 overnight. At 20 it missed all
80 address attempts and all 124 animated UR attempts. Do not compare
low-light changes across sessions without rerunning the baseline.

The panel sweep gave 47/48 at 28 and 46/48 at 24 for the address. At 20,
contrast 160, 200 and 240 each gave 0/48. Changing the auto-exposure
target to 52 gave 5/48 and targets of 85, 130 and 160 gave 0/48. Increasing
global exposure or contrast alone did not give a reliable solution.

## Moving the reader into Rust

[Reader implementation and telemetry](../../qr/README.md). The camera,
application and pinned ZXing decoding algorithms stayed fixed for this
comparison. The application still receives bytes or a miss. Fast attempts
use one call through the new adapter. The full search can issue up to four,
including both local thresholds at high gain. The private scratch buffer
is initialized as needed and cleared on exit.

The first Rust build `76c9a957` passed 20 preview reopenings with median
225047 µs ready and 240 ms first verified address. It passed both
interleaved still captures, the QR fixtures including rotation and
inversion, the meter and all seven application routes. At 255, the
address took 558 ms. At 24, SeedQR took 986 ms. The animated UR PSBT
completed at 255 in 2107 and 1603 ms (10 and 15 symbols/s), and at
24 in 2836, 2641 and 2982 ms (10, 15 and 20 symbols/s). These are
single app runs with the public digest and routing checks.

| Target | Gray | Matches | Steady attempts/s | Median reader µs on hit | Other scan µs on hit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Address | 255 | 60/60 | 29.99 | 7603.5 | 1582.5 |
| Address | 24 | 62/70 | 30.01 | 7289 | 3223.5 |
| SeedQR | 24 | 54/56 | 29.97 | 7004 | 3238.5 |
| UR at 10 symbols/s | 24 | 76/124 | 29.99 | 7808 | 3238.5 |
| UR at 15 symbols/s | 24 | 114/124 | 30.00 | 7789 | 3298 |
| UR at 20 symbols/s | 24 | 51/124 | 30.20 | 7864 | 3222 |

Matches include duplicates. Steady attempts use the second half of the
probe. Other scan time includes preparation and wiping. At 20 the address
still had 0/60 matches. Median miss time there was 75.3 ms in reader
calls and 6.1 ms elsewhere in the scan. The ISP itself took about 9 ms.

ZXing reports standard model variants under the QRCode family. The first
instrumented image recorded those as zero. Image
`cabbaf91699c7b37286cf408bc26df814fde0eb70b4666dac9dd03042fc98a22`
corrected the diagnostic classification. All successful symbols were
reported as standard QR across 44/44 bright address matches, 50/70 bright
animated matches and 57/60 SeedQR matches at 24. These trials used 10
symbols/s for UR. The bright address median was 7597 µs in ZXing and
1607 µs in the rest of the reader.

The corrected build also passed the generic QR fixtures and all four
application checks. The address took 558 ms, SeedQR 987 ms, and animated
UR at 10 symbols/s took 2140 ms at 255 and 2674 ms at 24.

## SC3336 spatial Bayer denoising

The startup replay leaves the ISP32 Bayer 2D noise reducer enabled at
its ISO 50 values. Full Pico preview can now select a fixed calibration
with `camera.start_preview(bayer_nr_iso=1600)` or the optical probe's
`--bayer-nr-iso 1600`. Valid indices are 50 times powers of two through
51200. The number selects a denoising table. It does not set sensor gain,
integration time or a photographic ISO. Omission keeps the replay, and
`camera.meter()['bayer_nr_iso']` reports 0 in that case. There is no
temporal denoising, extra DMA allocation or change to still capture.

[Table generation](../../bayer_tables.rs) reuses the Rust calibration
model and the pinned SC3336 normal linear LSNR profile. It follows the
SDK's `isp_baynr_config` packing in `isp_params_v32.c`. The build checks
all 38 ISO 50 words, both writes to the enable register and the addresses
of every possible difference. Only Gaussian guidance, bilateral thresholds
and weight, sigma Y and gain Y may change. The profile is set before
streaming ISP frames. Automatic per-frame switching remains off.

The first strict readback test failed even at ISO 50. In a temporary
instrumented image (`f7884d39`), all 11 profiles read back bit 31 set
in CTRL after the first frame. The final six gain words at 0x3a80–0x3a94
always returned zero. The other 31 words matched, including the two gain
words at 0x3a78 and 0x3a7c. We retain the reference writes, mask only
CTRL bit 31 and check the first 32 words. The optical results cannot
establish whether the last six words have an effect on this silicon.
`mise run baremetal:camera:bayer` checks profile bounds, enable order and
every single-bit error in the readable portion using synthetic rows.
[The board gate](../../micropython/camera_bayer_gate.py) exercises all
11 real rows between two default sessions, checks manual controls and
rejects nine invalid indices.

In that instrumented sweep, bright addresses gave 16/16 on each of replay,
50, 1600 and 3200. At gray 20 all eight settings missed the address
(32 frames each) and the 5-symbol/s UR PSBT (48 frames each). At 16
they also missed SeedQR (32 frames each). At 24 the same animated
fixture at 15 symbols/s gave the following matches in acquisition order.

| Bayer preset | 12800 | 6400 | 3200 | 1600 | 800 | 400 | 50 | Replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Matches of 48 | 44 | 42 | 43 | 22 | 34 | 24 | 28 | 31 |

These are single runs with varying camera and display phase. At 20 even
the best preset failed to restore a readable signal for the existing
reader. Keep the fixed control for repeatable experiments.

Corrected RAM image
`0bc121a7c5966156d87ebf06280d45e65d0cf9732081dc50d6e71d7cb72531ac`
passed the board gate, meter, manual controls, 20 preview reopenings
(median 224927 µs ready, 240 ms to first address) and both interleaved
stills. The default app paths passed for the address at 255 (557 ms),
SeedQR at 24 (987 ms) and the 10-symbol/s UR PSBT at 24 (3416 ms).

## SC3336 control bus

The pinned Linux SDK's `arch/arm/boot/dts/rv1103-luckfox-pico-ipc.dtsi`
requests 400 kHz for I2C4 with the SC3336 at 0x30. The controller uses
the RK3399-compatible v1 timing calculation in
`drivers/i2c/busses/i2c-rk3x.c`. With the existing 24 MHz parent and
300 ns rise and fall allowances from `drivers/i2c/i2c-core-base.c`,
round 1300 + 300 ns low and 600 + 300 ns high up to 5 and 3 groups of
eight clocks. CLKDIV is 0x00020004, giving 375000 Hz. SDA configuration
3 encodes as 2 in bits 9–8, with both START and STOP encoded as 0.
The [driver](../../src/i2c.rs) applies the tuning to each START.
`camera.meter()['sensor_i2c_hz']` reports the divider's nominal rate.
There was no oscilloscope measurement of the waveform.

The first identification stays at 100 kHz. Only Full Pico preview
checks ID again at 375 kHz. If setup fails it restores the original
divider, checks identity and restarts configuration from sensor reset
once. Live control errors still propagate. The mode table, exposure
and gain readbacks, 24 MHz sensor MCLK in the receiver, frame timing,
80 ms control settling, RAW slot checks and still path are unchanged.

| 20 openings, medians | First ISP µs | Ready µs | First address ms | Second fetch ms |
| --- | ---: | ---: | ---: | ---: |
| 100 kHz, `0bc121a7` | 206941.5 | 224927 | 240 | 341 |
| 375 kHz, `3ebbe227` | 163212 | 180551.5 | 191 | 297 |

Image `3ebbe227232c0a0ae4b3848290dbc1dc9f272dbfdd47e45a8d1630e8795162d5`
reported 375000 in all six meter samples. The 20 bright first reads
matched, the heap returned to baseline, and stills after openings 6 and
20 took 4991133 and 4992250 µs. The Bayer, meter, manual, flicker, color,
persistent preview and native QR gates passed. The app read the address
at 255 in 509 ms and SeedQR at 24 in 938 ms. UR PSBT completed in 1566 ms
at 255 and 15 symbols/s and in 2126 ms at 24 and 10 symbols/s. The
sustained sensor cadence is still about 30 frames/s.

The temporary `e584d832` build forced the fast configuration check to
fail after the real sensor sequence had succeeded. The retry reset and
configured the sensor at 100 kHz, reported that divider, and produced
frames. This checks the software recovery path on a working camera.
There was no physical bus fault or test of marginal wiring.

### Preparing calibration during wakeup

Full Pico preview decodes the pinned feedback JSON once during the
20 ms sensor wakeup. The board timer still enforces the entire delay
before I²C. No sensor configuration, timing estimates, frame access or
exposure decisions move into that interval. Rust passes the value by
ownership to the new session, so a failed open drops it automatically.

RAM image `d4415c9f2008834f41045999999218b64a085af7f9d543992d0de50450e6c626`
gave median first ISP 163215.5 µs, ready 177618.5 µs, first verified
address 188 ms and second fetch 297 ms. It saved another 2933 µs of
ready time against the bus change alone. All 20 first reads, heap
checks and both still captures passed.
