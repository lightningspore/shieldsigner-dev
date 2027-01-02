# Test your ShieldSigner

Check the full-size Pico’s display, controls and camera. Run this once on the bench and repeat it after fitting a case. Leave the smartcard and microSD slots empty. No wallet is needed.

**Use public test data only.** The development firmware has a USB console. Never enter a real seed or passphrase.

## Start the device {#boot}

Connect a USB data cable to the **Pico’s own USB port**. The other USB port on the carrier only supplies power. Use one power source at a time.

If the app is already running, go straight to the screen check. Otherwise [load the test firmware over USB](PICO-FIRMWARE.md). This prototype runs from RAM, so you’ll need to reload it after disconnecting power.

## Check the screen and controls {#screen}

1. Look for the splash screen and development warning. The picture should be upright and fill the full width of the screen.
2. Acknowledge the warning. Use the left buttons to move between menu items. Each press should move the highlight once.
3. Open **Settings → Version**. Check the version appears, then go back to Home. If the controls stick only with a case fitted, check the bezel and button retainers.

## Scan this code {#scan}

From Home, choose **Tools → Text QR Code → Decode QR code**. Aim the camera at the entire square, including the white border.

![Public test QR containing SHIELDSIGNER TEXT QR 1](pico-test-qr.svg)

**Expected result** — the screen shows `SHIELDSIGNER TEXT QR 1`.

Back out and scan it again. The camera preview should restart and the same text should appear.

## Check all eight buttons

For a complete input check, [start the button test](PICO-FIRMWARE.md#buttons). Press and release each of the five left buttons and three right buttons once. The screen should finish on **8/8 OK**. The test interrupts the app, so run it last.

## If something goes wrong

- **Black screen** — check that you used a data cable on the Pico and loaded the RAM build after the last power cycle.
- **Only part of the screen lights up** — check that you loaded the full-size Pico build. The earlier Mini uses a square screen.
- **Dark camera preview** — disconnect power, reseat the ribbon, then reload the firmware.
- **The code won’t scan** — use the text scanner under Tools. Move back until the white border is visible and tilt the screen to reduce glare.

These checks cover the screen, controls and camera. [Automatic card detection is still under investigation](../variants/full-size-pico/ERRATA.md). The optional [smartcard applet checks](SMARTCARD-APPLETS.md) use a reworked development board.
