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
