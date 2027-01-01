# Reading a dim display under a room light

On 2027-01-01 a lamp came on during the optical sweep. The reworked Full
Pico saw a strong reflection on one side of the panel. Everything here
used the same SC3336, the same stand and public fixtures. The QR deck
was centered at offset (−128, 0). Panel gray is an 8-bit drive setting.
These are bench measurements on one unit.

## Separating exposure from contrast

Before the lighting change the 30-byte animated transaction at gray 24
and 10 symbols/s matched on 23 of 30 frames. With the lamp on, the
final automatic gain code fell from 3735 to 1454 (divide by 128 for
gain). All 30 frames missed. The address and SeedQR also missed all
30, while the bright address matched on all 30. Holding approximately
the same exposure product gave the following results.

| Shutter lines | Gain code | Matching UR frames out of 30 |
| ---: | ---: | ---: |
| 1224 | 1440 | 0 |
| 816 | 2160 | 0 |
| 408 | 4320 | 0 |
| 272 | 6480 | 0 |

The [field measurements](optical-sweep.md#measure-alignment-and-reflections)
show why changing the room helped. With shutter and gain fixed, the
weakest difference between black and gray 24 grew from 7 to 21 luma
levels after shading. A new alignment fit measured 25. If a reflection
crosses the target, shade the panel first. Keep the QR, its white
border and the camera fixed for comparison. Retest after moving a lamp.

## What survived the reflection

On RAM build `738a6590` none of 23 luma variants decoded the gray 24
address (10 frames), SeedQR (12) or animated transaction (30). In the
same lighting, some of the blue backlight was still distinguishable
from the reflection in the ISP's Cb samples.

A second diagnostic, `2db75e32`, ran 32 transforms on each of 87 frames
after 15 warm-up frames per target. It checked the returned bytes against
the public deck by SHA-256. Each row of [the frame table](../../evidence/camera-glare-frames.csv)
compares exactly the same frames. No unexpected result appeared. The
diagnostic spent much longer on each frame than the live reader, so these
counts measure readability only.

| Gray 24 target | Subsample | 2×2 mean | Cb contrast alone | Both local reads agreed |
| --- | ---: | ---: | ---: | ---: |
| Address | 0/8 | 0/8 | 7/8 | 8/8 |
| SeedQR | 0/8 | 0/8 | 8/8 | 8/8 |
| Animated UR | 0/20 | 0/20 | 12/20 | 15/20 |

The [Rust reader](../../qr/README.md) adds four times the difference
between Cb and 140 to the mean luma of the corresponding 2×2 cell,
clamps to 0–255, smooths, then applies two local thresholds. It accepts
a transformed result only if both decode to identical bytes. The live
camera buffer and LCD image stay intact. The generic luma API and the
pinned ZXing decoder are unchanged. The coefficient and offset were
selected on this panel. A neutral source, a different spectrum or
saturated pixels can defeat the method.

## Checking the application

[All 33 ScanView trials](../../evidence/camera-glare-app.csv) include
failed runs. Build IDs are SHA-256 prefixes of RAM downloads. The
diagnostic alternated the existing reader and a forced Cb pair, reversing
the order for the second pass. The two forced reads bypassed tracking.
A subsequent normal build from `72ef9f0` chose the method automatically.
The first six automatic trials used the same 2000 ms budget as the
unmodified reader. All three targets were at gray 24.

| Reader | Budget in ms | Verified routes | Address ms | SeedQR ms | UR ms |
| --- | ---: | ---: | --- | --- | --- |
| Original | 2000 | 0/6 | No reads | No reads | No reads |
| Forced Cb | 3500 | 6/6 | 716, 748 | 826, 822 | 2851, 2653 |
| Automatic Cb, `06220404` | 2000 | 6/6 | 711, 712 | 822, 821 | 2156, 1994 |

The budget is checked after incomplete attempts. Startup, the final
read, routing and cleanup can take total time over budget. The original
and forced runs used 320 ms settling and the automatic runs used 200 ms.
They saw sequential presentations, so do not infer a timing speedup
from this table. The fps column records the requested deck clock. A
static deck has only one image. Blank host playback counters mean the
diagnostic did not record them.

A longer repeat verified all six ordinary trials. Two UR scans took
2149 and 4367 ms. At 15 symbols/s a run expired after 51 matches
covering 18 different symbols. At 20 another completed in 2248 ms.
A high match count alone does not establish successful reassembly.
At gray 24 and a shorter 3500 ms budget the compact 80-byte target
only partly decoded and 120 and 200 bytes yielded no matches.
Use the [repeatable sweep](optical-sweep.md) to check a new lighting
condition before choosing a display size or playback rate.
