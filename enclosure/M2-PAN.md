# Mini temporary build with M2 pan-head self-tappers

Use the Phillips **pan-head** assortment. Measure length under the head to the point. Check the heads sit flat, cover a 2.8 mm board hole and measure at most 4.2 mm wide and 2.1 mm tall. Leave the countersunk wood screws in their box.

| Screws | Where they go |
|---|---|
| 3 × M2 × 8 mm | Only the three deep wells on the back, through the base and carrier into the printed posts at H702–H704 |
| 20 × M2 × 6 mm | Four LCD screws, one under H701, four camera, five button retainer, two front closure and four rear cover screws |

The +5 mm case and guided buttons use the assembly order and orientation in [INSTALL.md](INSTALL.md). Replace its hardware list with the table above and four printed 5 × 12 mm posts. Use the new posts with tapered entrances at both ends. Keep self-tappers out of threaded brass spacers. Keep this version separate from the M2.5 kit. From the guided M2.5 build you can reuse the eight plungers and camera tray.

## Check the threads first

The optional **m2-fine-strip.stl** compares 2.10, 2.15 and 2.20 mm from the pointed end. Reuse one shim and the same screw, starting in the middle. Use the smallest hole that seats without excessive force and clamps firmly. If a different size wins, adjust m2_pilot in one-screw.scad and the expected diameters in check_meshes.py before rebuilding.

1. Print **post-test.3mf** in the intended material at 100% with a 0.4 mm nozzle, 0.20 mm layers, four walls and supports off. It contains a spare post and two disposable 1.6 mm shims.
2. Pass one M2 × 6 screw through each shim into opposite ends of the post. Start straight and turn by hand just until snug. Each tip enters 4.4 mm, leaving 3.2 mm between tips. The point contributes less grip than the full thread. Check that both shims stay clamped and the post stays intact. Stop if it splits, turns white, binds or strips. The model uses a 2.15 mm pilot based on the fine strip test. This exceeds the nominal M2 thread diameter, so retention depends on the actual printed bore and screw. Reject any fit that spins freely.
3. If the test passes, print **print-plate.3mf** with the same settings. It includes four fresh posts. Clear the three wells of bridge strands. With power disconnected, start the post threads using the shims away from electronics, then remove the screws and shims. Clear debris and gently follow the threads when assembling. Keep each screw centered. Hold each post so it cannot spin.
4. Check the display rests flat, the header seats and all buttons release. Never use the longer screws in the bezel. Their points could pierce the front. Keep the two shims out of the assembly.

Run `mise run enclosure:m2-pan:verify` to regenerate both plates and check the assembly and P1S slices in `dist/enclosure-m2-pan/`. Software checks cover nominal geometry. Thread strength and real switch feel still need a physical test.
