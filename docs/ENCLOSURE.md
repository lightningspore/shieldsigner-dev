# Printed enclosure for the modular carrier

This prototype case fits the 160 × 70 mm pill carrier with the eight-pin HOTHMI display and socket-mounted Luckfox Mini. The outside is 176 × 82 mm, with a removable rear service cover. Digital fit and slicing checks cover the current CAD assembly; verify the purchased camera and a first print before assembling the full device.

## Which print kit do you have?

**For the deeper Mini case with one screw size**, follow the [M2.5 × 6 installation guide](../enclosure/INSTALL.md) instead of the hardware list below. This experimental version provides 24.4 mm from carrier underside to flat floor. Build it with `mise run enclosure:one-screw`. Its two tall closure posts reach all the way up to the bezel. Use the matching plate and hardware together.

The original download plate, viewer and instructions below cover the standard Mini case. It has 19.4 mm from the underside of the carrier to the flat floor and uses five screw sizes. With the nominal 16.22 mm Mini assembly, it leaves 3.18 mm of floor clearance. The modeled USB plug has just 0.65 mm of extra clearance at the opening.

## PCB assembly fit model

The [full PCB fit kit](../hardware/FIT-MODEL.md) includes a case-aligned STEP assembly, standard-unit GLBs, and case STL parts already positioned for assembly. The website's **PCB assembly** view removes the shell; **Case fit** makes it transparent. Hide the display or Luckfox body to inspect mating headers.

Nominal exported stack: **35.52 mm** high, **12 mm** display spacers, **8.5 mm** female socket bodies, **2.54 mm** pitch. The LCD header inserts 5.04 mm with a 0.96 mm housing gap; Luckfox headers insert 6 mm with housings touching. Exact purchased header contact depth and tolerances remain unverified. Read the fit-kit guide before selecting sockets or moving the assembly into another case.

## Parts and printing

The design follows SeedPills' approach of independent parts with broad, flat print faces and explicit fit clearances. Two shells close with screws. Separate button plungers, retaining plates and camera clamps avoid trapped supports and delicate snap clips.

| Print file | Quantity | Orientation |
|---|---:|---|
| base.stl | 1 | Broad rear face on bed |
| bezel.stl | 1 | Broad front face on bed |
| button.stl | 8 | Button face on bed, stem upward |
| retainer-left.stl | 1 | Flat on bed |
| retainer-right.stl | 1 | Flat on bed |
| camera-tray.stl | 1 | Flat support ring on bed |
| camera-clamp.stl | 1 | Flat on bed |
| service-cover.stl | 1 | Outside face on bed |

The portable 3MF contains these 15 independent objects. Start with the P1S, 0.4 mm nozzle, PLA and 0.20 mm layers: four walls, five top/bottom layers and 20% gyroid infill. Supports and prime tower are disabled. The complete plate slices as one plate, approximately 5 hours 30 minutes with the current preset. The saved report records the exact slicer result. Re-slice for your printer and material rather than sending another machine's G-code.

The shells use 2.4 mm faces, vertical walls and a 45° transition into the locating lip. Printed holes may need gentle deburring. Keep the 0.3 mm radial lip clearance and 0.3 mm radial button clearance free of paint or adhesive. Print the small camera pieces first and test the camera fit before committing to the large shells. The optional button-fit coupon has 7.2, 7.4 and 7.6 mm holes from left to right; test a button in the middle hole before printing the bezel.

## LCD window fit

The eight-pin HOTHMI display sits **behind the bezel** on four 12 mm spacers. Only the image needs to show through the window. The [module drawing, page 5](../reference/pdfs/HOTHMI-HTM-TFT028A16-SPI.pdf) gives a 57.6 × 43.2 mm active area and a 59.6 × 45.2 mm viewing area. The 58.6 × 44.2 mm window leaves 0.5 mm around the pixels on each side while covering the outer 0.5 mm of the viewing area. The frame stays inside the case.

With the LCD seated on all four spacers, the model leaves 0.9 mm between the screen plane and the inside face of the bezel. Dry-fit the bezel with the power off. The seam should close without pressing on the display. If it rocks or leaves a gap, check the spacer height, header seating and screw heads before tightening. Once seated, look straight at a full-screen image and check all four edges. If an edge is hidden, check the module type and alignment before enlarging the window.

## Fasteners

For the standard base, set aside **23 machine screws and four threaded spacers**. These replace the standalone LCD screw arrangement. Measure countersunk screws end to end, including the flat head. Measure pan-head screws from under the head to the tip. Use 90° countersunk heads. The modeled M2.5 and M2 countersunk heads are 5 mm and 4 mm across respectively.

| Hardware | Quantity | Use |
|---|---:|---|
| M2.5 female-female spacer, 12 mm long, at most 5 mm outside diameter | 4 | LCD to carrier |
| M2.5 × 30 countersunk machine screw | 5 | Three base mounts and two shell closures |
| M2.5 × 4 pan-head machine screw | 5 | Four LCD top screws and one carrier underside screw |
| M2 × 5 pan-head screw | 5 | Button retaining plates |
| M2 × 10 pan-head screw | 4 | Camera clamp and tray into base posts |
| M2 × 6 countersunk screw | 4 | Rear service cover |

Use M2.5 × 0.45 and M2 × 0.4 threads. Check that the spacers accept the long screws from below. Through-threaded brass spacers are a good choice. The optional `lcd-standoffs-fit-test.stl` contains four unthreaded 12 mm height gauges for dry fitting only. Generate these separately with `mise run enclosure:lcd-gauges`.

The three long base screws engage the LCD spacers by approximately 6.6 mm. The LCD top screws engage about 2.4 mm, leaving about 3 mm between opposing screw tips in each 12 mm spacer. Do not add thick washers without recalculating engagement. Printed M2 pilots are 1.6 mm; shell closure pilots are 2.1 mm. Form or tap plastic threads slowly, stopping if a post starts to split or the screw bottoms out.

## LCD fastener map

Look at the **display side** with the five-button cluster on your left and the Luckfox USB opening at the top. All four holes get a 12 mm spacer and an M2.5 × 4 pan-head screw from the LCD side. The map shows the screw that enters each spacer **from below**.

```text
                     Luckfox USB / microSD
              H701                         H702
       M2.5 × 4 from carrier       M2.5 × 30 from base

  5 buttons                  LCD                     3 buttons

              H703                         H704
       M2.5 × 30 from base         M2.5 × 30 from base
                       Carrier USB / card
```

Use the two remaining M2.5 × 30 countersunk screws at the far left and right ends of the bezel.

## Why one base post is absent

The carrier's upper-left LCD hole lies in the Luckfox USB and microSD insertion path. It retains its LCD spacer, secured to the carrier with the short underside screw, but has no post extending to the case floor. The other three holes form the base mounting triangle. This preserves all four LCD supports while keeping the Luckfox ports clear, without changing the PCB.

The Luckfox connectors are recessed inside the enclosure. The north-edge opening admits the USB plug and microSD insertion path. Remove the rear service cover to reach the card and latch directly; do not force a card into the case opening by feel.

## Camera fit

The camera tray reserves a **26 × 26 × 1.2 mm PCB**, a centered **14 mm diameter lens with 10 mm front height**, and a **16 × 4 × 2 mm rear connector** at the ribbon exit. These are adjustable enclosure assumptions, not manufacturer CAD for the purchased low-profile camera. Measure board thickness, lens position and edge components before printing. The 22 mm clear opening captures centered boards with 24–26 mm edges, including a 25 × 24 mm board. Keep the supported 1–2 mm board margin clear of components; the north side is open for the ribbon. Center a smaller board over the aperture and hold it there while tightening the clamp.

The [documented low-profile SC3336 listing](https://cryptoguide.tips/product/luckfox-pico-camera-module-3pm-sc3336/) specifies a 10 mm high camera. The ordinary [Luckfox SC3336 camera drawing](https://wiki.luckfox.com/SC3336-3MP-Camera/) describes a taller assembly and must not be used as evidence that its lens fits this case. Change `camera_board`, `camera_clear_opening`, `camera_pcb_thickness` and the tray geometry to match the actual module. A board smaller than 24 mm needs a matching tray, rather than tightening the clamp against empty space.

Route the matching Luckfox ribbon with power off, away from screw tips and the card socket. Leave a gentle service loop and verify the connector contact orientation and permitted bend radius for the actual cable. The pink segments in the 3D model reserve a 12 mm wide routing corridor. They indicate free space rather than the manufactured shape or fold pattern of a particular cable. The flexible ribbon's final routing and retention remain a first-article assembly check.

## Assembly order

1. Deburr the printed parts. Test the locating lip, button sliding fit and camera tray separately. Keep electronics and power disconnected while forming plastic threads; remove all debris afterward.
2. Place the camera in its tray with the lens facing the rear opening. Fit the clamp and four M2 × 10 screws. Tighten only enough to retain the board without bending it. Confirm the lens and ribbon exit remain clear.
3. With the carrier out of the case, install the H701 spacer using one M2.5 × 4 pan-head screw from the underside. Fit the Mini on the rear of the carrier, with the microSD slot facing outward. If it is already soldered in place, check access to the H701 screw and clearance around the solder joints. Do not bend the header rows to make room.
4. Connect the camera ribbon while you can still reach its latch. Lower the carrier onto all three posts. Check that it rests flat without pressure on the Mini or ribbon. Test USB plug and microSD insertion with power disconnected. If anything binds, lift the carrier out and correct the interference.
5. Hold the remaining three spacers over H702–H704. Start the three M2.5 × 30 countersunk screws from the back of the base, through the carrier and into the spacers. Tighten evenly. Seat the LCD on all four spacers, mate its eight-pin header and install four M2.5 × 4 pan-head screws from the front.
6. With the bezel upside down, insert eight buttons from inside. Fit three M2 × 5 pan-head screws on the five-button retainer and two on the three-button retainer. Each button must slide freely and stay captured when the bezel is turned over.
7. Lower the bezel onto the base without trapping the ribbon. Check the seam, screen clearance and every button before installing the two M2.5 × 30 closure screws. Fit the rear service cover with four M2 × 6 countersunk screws.
8. Confirm card insertion, USB connections, microSD service and a clear camera image. Run the [modular bring-up procedure](MODULAR-ASSEMBLY.md) with disposable test data.

Revision 0.0.6-dev uses the [C&K switch drawing](../reference/pdfs/CK-PTS636.pdf): 2.5 ±0.2 mm height and nominal 0.25 mm travel. The SCAD measured-height parameter sets a 0.15 mm rest gap, with a 0.40 mm stop. Its conservative 2.7 mm default avoids preload but shorter switches may not actuate: measure each soldered switch, generate the matching plunger with `-D button_switch_height=...`, and test the coupon. Actual print, solder and travel tolerances still require adjustment. The published 0.0.1-dev enclosure belongs to the older PCB; do not mix release files.

## Rebuild and review

Source geometry is [case.scad](../enclosure/case.scad). Run `mise run enclosure:verify` for the full ordered build, fit, fastener, button-motion, exploded-model, plate and slicing checks. Run `mise run enclosure:build` to render the meshes and check manifoldness, bed bounds, print Z, printed-part collisions and reserved access spaces. `mise run enclosure:fit` checks the native hardware mesh and regenerates assembled/exploded GLBs. The hardware mesh is generated by `enclosure/export_hardware.py` from the native assembly STEP; its cache must match the current board and models.

For a fresh design checkout, run `mise run kicad:setup`, `mise run variant:lcd:review`, `mise run enclosure:hardware`, then `mise run enclosure:verify`. KiCad exports require hydrated Git LFS models. The native STEP import can take several minutes; its mesh cache is reused by subsequent enclosure iterations.

`enclosure/print_plate.py` builds the portable 3MF. `enclosure/slice.py` resolves the full official Bambu profile inheritance, slices it and rejects a fallback bed size, missing objects or enabled supports. Generated files live in ignored `dist/enclosure/`; portable source remains in `enclosure/`.

The hardware collision check retains closed native solids and reserves conservative bounds for open supplier-model surfaces. It does not prove physical print tolerances, thermal behavior, cable durability or switch feel. Confirm those on the first assembly before treating the case as qualified hardware.

The 0.0.11-dev PCB replaces the former J302 header with factory SMT bench contacts TP901 (+5 V) and TP902 (GND). The existing case has no wire exit or strain relief for injected power; use USB-C for enclosed operation. New H705-H708 bracket holes are for custom printed hardware and do not add posts to this case. Use only one regulated 5 V source at a time.
