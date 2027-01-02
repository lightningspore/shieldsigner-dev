# Smartcard Tools on the full-size Pico

On the reworked development board, insert a public demo card and open
**Tools → Smartcard Tools**. The 1 kΩ presence bypass makes an empty slot
look occupied. Opening Tools does no card I/O. Selecting Smartcard Tools
starts a fresh check at 3 V. **Keep the card seated during a read.**

| Java Card menu | Shutdown warning |
| --- | --- |
| ![Play Movie, View Picture, Card Info and Check Again on the native LCD](../images/smartcard-menu.png) | ![Power unknown with Retry Power Off as the only action](../images/smartcard-shutdown.png) |

These are 320×240 framebuffer captures. The shutdown warning was deliberately
rendered for inspection.

- **Play Movie** reads the clip once. OK or Left exits. KEY1 pauses and resumes.
- **View Picture** reads the still. OK or Left exits.
- **Card Info** reports the transport and the result of the wallet check.
- **Check Again** probes the current card after a swap. Each playback also
  activates the card again and reselects the requested applet.

Left cancels an in-progress transfer. Wait for shutdown before removing
the card. Playback and picture display use RAM after the reader confirms
the slot is inactive. If **Power unknown** appears, leave the card seated
and choose **Retry Power Off**. This sends only shutdown and status requests.
If the warning persists, disconnect power before swapping.

## What the reader checks

The [Rust encoder](../../src/sec1210/command.rs) has a fixed command list.
The [reader](../../app/seedsigner_port/smartcard.py) validates the serial
checksum, message type, slot and sequence. It requires the tested 22-byte
JCOP3 answer to reset before setting T=1 parameters and negotiating a
96-byte receive limit. A different profile stops before any applet command.
A matching profile or application name does not authenticate a card.

The first two selections use the names from
[pysatochip](https://github.com/Toporin/pysatochip/blob/0b95382ec388ae3778968681da096997b7055cf3/pysatochip/CardConnector.py#L188-L194).
The first successful wallet selection leads only to
[GET STATUS](https://github.com/Toporin/pysatochip/blob/0b95382ec388ae3778968681da096997b7055cf3/pysatochip/CardConnector.py#L520-L538).
The screen shows the applet version when supplied. There is no PIN entry,
provisioning, secret access or wallet signing path. Browser card actions
remain separate fixtures. The USB development console is enabled. Keep
real seeds and funds off this build.

Two `6A82` replies allow the reader to check Card Cinema and Gallery.
A `6999` from the first SELECT permits trying Satochip, but cannot establish
that the first applet is missing. See the
[Java Card status definitions](https://docs.oracle.com/en/java/javacard/3.1/jc_api_srvc/api_classic/javacard/framework/ISO7816.html#SW_APPLET_SELECT_FAILED).
The [viewer](../../app/seedsigner_port/smartcard_view.py) accepts only
SHA-256 matches for the known [movie](../../movie-card/README.md) and
[picture](../../image-card/README.md) files. An interrupted or unrecognized
file never reaches the display.

## Bench record · 2027-01-02

One full-size carrier, board number unrecorded, with forced presence on SC1.
The public Ocean/Moon card stayed seated. Firmware source `cdca520`, profile
`full-pico-autostart`, RAM download only.

| Check | Result |
| --- | --- |
| SeedKeeper and Satochip | Both returned `6A82`. No wallet applet selected. |
| Cinema and Gallery | Both returned `9000`. All 300 movie and 121 picture blocks matched their public files. |
| Direct reads including shutdown | Ocean 24,000 bytes in 9.212 s and Moon 9,680 bytes in 4.079 s without progress rendering |
| Native app | Boot, warning, Home, Tools, Card Info, 144 movie frames, 120 doubled picture rows, Check Again and back to Home in 37.554 s with scripted input |
| Dropped block reply | Discarded the response to block index 60. A separate inactive status allowed the app to report the error even with a missing PowerOff reply. |
| Dropped shutdown replies | Discarded three pairs of replies after the failed block. Retry sent only PowerOff and GetSlotStatus. The Pico reported Slot off and an independent status check agreed. |

Physical removal during a transfer and automatic detection remain open in
[PCB-003 and PCB-005](../../../variants/full-size-pico/ERRATA.md).
The wallet checks below use simulated cards. Neither result qualifies a
physical SeedKeeper or Satochip card.

## Repeat the checks

From the repository root, the host checks need no attached reader.

```sh
mise run baremetal:smartcard:check
mise run baremetal:smartcard:sim
```

The second task downloads pinned Java sources for
[SeedKeeper](https://github.com/Toporin/Seedkeeper-Applet/tree/2e59f0653c5dd39f6793ee5c41ee7344ffdeb48f)
and [Satochip](https://github.com/Toporin/SatochipApplet/tree/3e99a03a84a3ffb83b3245400d62931a2f2d0cce)
and checks the jCardSim 3.0.5.11 jar digest on first use. It feeds the Rust
encoder's SELECT and GET STATUS commands to fresh, in-memory applets. The
Python reader then sees the replies through a simulated transport with
non-version fields cleared. Expected applet versions are 0.1 and 0.2,
respectively.

For the device checks, load the [Full Pico RAM build](../proxmox-lab.md#full-size-native-application-on-the-stand)
on the dedicated USB development bench with the public movie and picture
card seated. The following scripts interrupt the running app and leave
the console at the prompt. They use no storage commands. Run them one
at a time on the host connected to the device.

```sh
mise exec -- uv run --python 3.13 --with pyserial==3.5 python baremetal/tools/usb_console.py --serial ss-pico-lcd --timeout 80 baremetal/micropython/full_pico_smartcard_gate.py
mise exec -- uv run --python 3.13 --with pyserial==3.5 python baremetal/tools/usb_console.py --serial ss-pico-lcd --timeout 80 baremetal/micropython/full_pico_smartcard_recovery_gate.py
```

Require `@@PASS smartcard-tools` and `@@PASS smartcard-recovery` with
confirmed inactive status. Restart the app at the USB prompt with
`from seedsigner_port import boot` followed by `boot.run()`.
