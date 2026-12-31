# ShieldSigner Mini • installation with one screw size

Use the **+5 mm Mini case** with two tall end posts, the 160 × 70 mm modular carrier, eight-pin HOTHMI display and low-profile camera. All 23 screws are identical. The four threaded spacers are the only other mounting hardware. This prototype still needs a physical fit test.

## Hardware

| Part | Quantity | Fit check |
|---|---:|---|
| M2.5 × 6 mm Phillips pan-head machine screw | 23 | 0.45 mm pitch, 6 mm measured under the head. Modeled head up to 5 mm wide and 2.1 mm tall. |
| M2.5 female–female threaded brass standoff | 4 | 12 mm body. A 4.7 mm hex across the flats measures about 5.43 mm across the corners. The model reserves 5.5 mm. |

Use a slim Phillips driver with at least 25 mm of reach and a shaft narrower than the 6 mm access wells. A wide bit holder can catch on the opening. The printed 2.1 mm pilots take the same screws directly. No inserts, washers or separate nuts are needed.

**Test the spacers first.** With power disconnected, try a screw through a 1.6 mm board or a 1.6 mm scrap shim into each end of each standoff. It should seat with light finger pressure and have at least 4.4 mm of usable thread at each end. At H701 the two tips leave a nominal 3.2 mm gap. The three deep base wells give about 2.4 mm of engagement from below. Stop if a screw binds or bottoms out. The printed height gauges are unthreaded and only for dry fitting.

## Try the guided buttons on an original bezel first

Run `mise run enclosure:button-trial` and open `dist/button-trial/print-plate.3mf`. This small plate has three flat-ended plungers and a right retainer for the original M2 × 5 screws. Print the tubes pointing up. Install the buttons from inside the unpowered bezel, then slide the retainer over their stems with the tubes pointing toward the PCB. Start both screws loosely. Center the plate until every button moves freely, then tighten gently.

Test each button in the closed case at the center and all four edges. Check for a distinct click, clean release, no sticking and no neighboring switch activation. Stop if closing the bezel holds a switch down. Check stem burrs and guide alignment before changing clearances. The full case uses the same guided plungers but thicker M2.5 retainers. Keep the two retainer versions separate.

The guide runs 11.6 mm toward the switch. Its 4.6 mm bore takes the 4 mm shaft with a flat 4 mm tip. The default assumes a soldered switch height of 2.5 mm, leaving 0.15 mm nominal rest gap and 0.25 mm nominal switch travel. If the actual height differs, measure from the carrier surface to the released actuator and set `button_switch_height` in `guided-buttons.scad` for that button. A taller switch may be preloaded and a shorter one may miss.

## Print and dry-fit

1. Use the matching `print-plate.3mf` in millimetres, at 100% scale. Slice for your printer. The P1S test used PLA, a 0.4 mm nozzle, 0.20 mm first and subsequent layers, four walls, five solid layers each side, 20% gyroid and supports off. Keep the two short bridge layers over the three driver wells. Check the wells for sagging strands before installation.
2. Print one base, bezel, service cover, camera tray, camera clamp and each of the two retainers, plus eight buttons. Use the new flat-ended buttons in place of the original narrow tips. Check that each slides freely and actuates its particular switch.
3. Disconnect power. Measure from the underside of the carrier to the furthest point of the installed Mini, including both solder rows and pin tails. Subtract this from **24.4 mm** for the flat-floor gap. Leave room for print tolerance and the ribbon. The model allows a 5 mm outward shift of the Mini and its USB and microSD paths. Check both ports with the real plug and card. Long pin tails alone do not move the ports.
4. Start the plastic threads gently by hand with the printed parts stacked in their final thickness. Keep electronics out while forming threads. Remove debris. Stop if a boss begins to split. Check the 26 × 26 × 1.2 mm assumed camera board, 10 mm lens height and ribbon reach against the purchased module.

## Assembly

View the carrier from the LCD side with the five-button group on your left and the Mini USB opening at the top. All four holes get a spacer and a screw from the LCD side. The diagram identifies the lower screws.

```text
                  Mini USB / microSD
        H701                         H702
   through carrier              through base

  5 buttons            LCD                3 buttons

        H703                         H704
    through base                 through base
                   Carrier USB / card
```

| Step | Screws | Installation |
|---|---:|---|
| 1. Camera | 4 | Seat the tray on the four locating posts. Center the lens over the back opening. Align the tray and clamp slots with the ribbon exit. Tighten evenly without bending the camera board. |
| 2. Upper-left spacer | 1 | Fit H701 from the underside of the carrier. No case post belongs here. Fit the Mini on the back, microSD facing out. If already soldered, check screw and ribbon access without bending the headers. |
| 3. Carrier | 3 | Connect the camera ribbon before lowering the carrier. Route it clear of the H703 post, card and screw tips. Check the board rests flat. Hold the other three spacers over H702–H704 and insert screws from the back through the deep wells. |
| 4. LCD | 4 | Mate the eight-pin header and seat the display on all four spacers. Fasten from the front. The glass stays behind the window. Nominal clearance to the bezel is 0.9 mm. |
| 5. Buttons | 5 | Place eight buttons into the inverted bezel. Install three screws on the five-button retainer and two on the other. Check free movement and capture. |
| 6. Shell | 2 | Guide the tall posts into the bezel. The seam should close without force. Check the ribbon, ports and buttons. Fit a screw at each end from the front. |
| 7. Service cover | 4 | Fit the rear cover and check that it seats. These screws and the two front closure screws have exposed pan heads. |

Before powering up, check for pinched cables, solder tails touching the floor, loose hardware and a bowed LCD. Test all four edges of the displayed image, all buttons and the camera on the first assembly. Do not use the screws to pull a misaligned case closed.

## Reproduce the plate

Run `mise run enclosure:one-screw` in the repository. The files go to `dist/enclosure-one-screw/`. With the native assembly cache and Bambu Studio installed, `mise run enclosure:one-screw:verify` also checks the modeled hardware, driver access, screw clearances and button travel, then slices the full plate. The original Mini download uses different hardware. Keep the two sets separate.
