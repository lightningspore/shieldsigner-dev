# ShieldSigner PCB issue log

This log covers the ten factory-assembled **full-size Luckfox Pico** prototypes, boards 01–10.
The [ordered PCB](kicad/SeedSigner-Plus-smartcard-pico.kicad_pcb) has SHA-256
`63e3f328641556eaf5764374b12a20466f621becbb02965a3414836f66003d2b`.

## Findings

### PCB-001 — Male headers on both the Luckfox Pico and carrier prevent mating

**Reported 2026-12-21.** The builder confirmed the mismatch during assembly. The reworked unit booted and exercised the LCD, buttons and reader. Per-pin continuity is unrecorded.

| Field | Record |
|---|---|
| Location | Rear of carrier, J203 and J204, both 20-position rows at U202 |
| Observation | The supplied Luckfox Pico modules came with male headers already soldered on. The assembled carrier also has male headers, so the Pico cannot plug into it. |
| Cause | The [assembly plan](manufacturing/ORDER.md) assumed an unheadered Pico fitted with Harwin M20-7822042 female sockets. The modules on hand have a different connector configuration. |
| Current boards | The builder manually soldered corresponding Pico and carrier pins together point to point across the header rows. Board IDs and the number of connections reworked are unrecorded. Removing the module now requires desoldering. |
| Verification | Before power-up, check orientation, continuity of each reworked connection and unintended bridges against the [full-size pin map](web-pinout.json). Record the board ID, results and boot test here. |
| Option A — keep the current carrier | Confirm availability of a full-size Luckfox Pico without headers. Fit two Harwin M20-7822042 female socket strips to the module underside, openings toward the carrier. Test one pair on an unreworked carrier before buying for the rest of the batch. |
| Option B — revise the carrier | For Picos supplied with male headers, evaluate carrier-side female SMT sockets. Verify the footprint, pin engagement, stack height and connector clearance with an actual module. |
| Decision pending | Compare availability, assembly effort and fit. Document the selected module and matching header types together in the BOM. |

### PCB-002 — Permanently fitted Pico obstructs soldering access to J701

**Reported 2026-12-21.** Confirmed on the unit reworked for PCB-001. The LCD operates after top-side soldering. Board ID is unrecorded.

| Field | Record |
|---|---|
| Observation | After point-to-point soldering the Pico in place, the builder could no longer easily reach the rear solder pads for the eight-pin J701 display header. |
| Impact | Normal through-hole soldering and inspection are difficult with the Pico fixed in place. |
| Workaround | The builder reported completing the installation after choosing top-side soldering at J701 with the Pico in place. |
| Remaining boards | Dry-fit both modules first. With the Pico removed, solder and inspect J701, check continuity and verify that the solder joints and pin tails clear the Pico before fitting it. |
| Next revision | Check soldering and rework access with both modules installed. Retain a removable Pico or move J701 clear of the module if permanent mounting is required. |
| Verification | The builder saw the 320 x 240 color test from the full-size Pico RAM demo. The first text screen appeared upside down. The demo now rotates it 180 degrees. Joint inspection and mechanical clearance remain unverified. |

### PCB-003 — No card-detect continuity on two assembled carriers

**Reported on two boards.** Cause unresolved. Board IDs and resistance readings pending.

| Field | Record |
|---|---|
| Observation | The builder heard no continuity beep between CARD DET (TP810) and ground during insertion tests on either board. The powered unit returned valid empty-slot replies on both SEC1210 channels while a card was reportedly inserted. No ATR obtained. |
| Design review | [Amphenol](https://www.amphenol-cs.com/product/7312p0225a13lf.html) specifies a normally open switch. The [drawing](../../reference/pdfs/C5417011.pdf) shows a nominal 29.2 mm insertion depth. The order ZIP has copper, mask and paste features at both switch pads. COM shares GND with TP904 and NO shares the presence net with TP810. Physical solder joints remain unverified. |
| Next check | With power removed, verify meter and ground contact, measure TP810 to ground in ohms with and without the card, and check insertion depth from the socket mouth. If fully inserted and still open, inspect switch actuation and hidden solder joints. |

**Temporary bypass test.** After the builder fitted a 1 kΩ resistor between TP810 and TP904, SC1 changed from absent to present/inactive. This confirms the reader sees the forced signal. Card contact was subsequently verified by ATR in PCB-004. The bypass masks removal as well as insertion.

**Detection retest after power cycle.** The builder reported repeated insertions during polling. All 360 SC1 status samples returned absent (2), from usb-20261222T060742.206920Z through usb-20261222T060918.995182Z. This test issued no activation commands. The explicit 3 V change applies only during activation. With forced presence, require manual activation and confirmed power-off before removal.

### PCB-004 — Automatic voltage selection fails with presence forced

**Firmware finding.** The original diagnostic requested automatic voltage selection. The [CCID 1.7.1 serial driver](https://github.com/LudovicRousseau/CCID/blob/1.7.1/src/ccid_serial.c) sets UR2 features to 0x100B2, with neither automatic activation nor automatic voltage selection advertised. The [power-on command](https://github.com/LudovicRousseau/CCID/blob/1.7.1/src/commands.c) supports explicit voltage selection. With the same empty socket and bypass, selecting Class B (3 V, bPowerSelect 2) changed 0x41/0xFB to 0x41/0xFE (present but mute). The reply took about 33 ms excluding the diagnostic's 100 ms receive-idle delay. Power-off and inactive status confirmed. This is consistent with waiting for an ATR. It does not measure the rail or prove a PCB fault.

On the reworked unit, automatic-voltage SC1 PowerOn returned CCID status 0x41 and error 0xFB (generic hardware error). No ATR was received. PowerOff and a subsequent status query both returned present/inactive. No APDUs were sent.

The same activation test with a second card (contact credit card) also returned 0x41/0xFB with no ATR. Power-off and the final inactive state were confirmed. The bypass prevents verifying physical contact from slot status alone.

Bench readings with the bypass fitted: TP901 measured 5.21 V. TP805 to ground measured about 0.886 MΩ unpowered with or without the card. TP805 read 0 V at idle. The builder saw no voltage rise during four spaced activation attempts, each returning 0x41/0xFB followed by confirmed power-off. Meter capture speed is unknown, so a short pulse remains possible.

The builder measured 3.275 V at C603 (SEC1210 VDD33), close to nominal 3.3 V. This is separate from the switched card supply at TP805.

Empty-socket control with the 1 kΩ bypass installed (USB log 20261222T060156.521830Z): after one startup UART retry, SC1 reported present/inactive. Automatic activation returned the same 0x41/0xFB as both card tests. PowerOff and the final status check both returned inactive. A card is not required to reproduce this error. This control could not establish contact or measure the transient voltage at TP805.

**Verified workaround, 2026-12-21 (local).** With the 1 kΩ bypass fitted, explicit Class B selection produced a mute response with the empty socket (USB log 20261222T060259.532689Z) and a valid 22-byte ATR with the contact credit card inserted (USB log 20261222T060420.044894Z, SC1 status 0). PowerOff and a separate status query both returned inactive. No APDUs were sent. Use explicit 3 V for this test. This verifies activation on one reworked unit with one card. Physical insertion and removal detection remain unresolved under PCB-003. The original blank card was subsequently retested with the bypass restored.

**Blank card transport verified.** At 3 V the blank card returned a 22-byte ATR consistent with JCOP3 SecID P60. A T=1 empty SELECT returned the GlobalPlatform card manager AID A000000151000000 and status 9000 (USB log 20261222T061147.398267Z). Power-off and inactive status confirmed. No authentication or persistent writes attempted. See [SELECT diagnostic](../../baremetal/micropython/full_pico_jcop_select.py).

**Card management metadata (USB log 20261222T061503.047888Z).** The same blank card returned 9000 for SELECT and both GET DATA requests. Tag E0 reported key IDs 01, 02 and 03, each version FF, type 80 and length 16 bytes. Tag 66 advertised GlobalPlatform 2.1.1 and SCP02 option 55. The descriptors do not establish the key values or permission to install. No authentication attempts or writes. The reader confirmed power-off and inactive status. The subsequent development-card tests are recorded below.

**Subsequent application tests.** On the reworked carrier with forced presence and explicit 3 V, the [checkpoint applet](../../baremetal/pocket-dungeon-card/README.md) retained three bytes across slot power cycling. Both development cards passed full readback after power cycling for a 9,680-byte [picture](../../baremetal/image-card/README.md) and a 24,000-byte [movie](../../baremetal/movie-card/README.md). The Pico displayed a 144-frame space loop in 12.182 seconds. These results apply to the bench setup only. PCB-003 remains open.

**Removal during a read.** The viewer exited to the Python prompt after a reported mid-read removal. The revised viewer retries power-off and checks for inactive status before allowing another read. A simulated mid-transfer failure, lost replies and a persistent active status passed recovery tests. The exact physical failure was not reproduced. Keep the card seated until playback starts or power-off is confirmed.

## Entry template

Use one ID per distinct issue, starting with **PCB-001**. If the same issue appears
on another board, add its number and evidence to the existing entry.

### PCB-___ — Short description

| Field | Record |
|---|---|
| Reported | Date and board number(s) |
| Location | Side, component reference, connector or pin |
| Observation | What happened, what was expected and under what conditions |
| Evidence | Measurements, photos or steps to reproduce |
| Impact | What is affected and whether testing can continue |
| Cause | Unknown until confirmed. Label any working theory. |
| Current boards | Workaround or rework and which units received it |
| Next revision | Proposed design change and link to the change when made |
| Verification | Retest procedure, result, board number and date |
| Status | Reported / Confirmed / Fix pending retest / Verified |

## References

[Assembly and orientation](manufacturing/ORDER.md) · [Display and Pico pinouts](PINOUT-REVIEW.md) · [Front](board-top.png) · [Back](board-bottom.png)
