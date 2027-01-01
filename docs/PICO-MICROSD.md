# Build the microSD card image

Turn the firmware you tested over USB into an image for the **full-size Luckfox Pico**. You can build the file on your computer without a card or a connected board.

**Experimental.** We’ve checked the image contents. Booting this image from a physical card on the full-size Pico still needs a test. Use public test data only.

## 1. Start with the tested firmware

Use the computer where you built the firmware. Start Docker and open a terminal in the ShieldSigner repository.

If you just built the full-size app, go straight to step 2. Otherwise, follow [Build the full-size image](PICO-FIRMWARE.md#build-the-full-size-image) first. You need the original build files, even if you have a copy of the USB download.

## 2. Create the image

```sh
mise run baremetal:full-pico:sd:prepare
```

The command checks the firmware and creates two files to keep together in `baremetal/build/`.

- **`full-pico-sd.img`** is the complete microSD image.
- **`full-pico-sd-manifest.json`** records the board profile, image size and checksum.

If the command reports a mismatched build, rebuild the full-size firmware. Building another board can replace the inputs. The older `app-sd.img` is for the Mini.

## 3. Verify the file

Run this from the same directory on macOS or Linux with `shasum` installed.

```sh
shasum -a 256 baremetal/build/full-pico-sd.img
```

Compare the result with `imageSha256` in the manifest. Check that `profile` is `full-pico`. If either check fails, stop and rebuild.

## 4. Try a spare card

The build stops at the image file. **Writing the image erases the selected card.** Back up anything you need and check the target’s name and capacity before writing.

1. In a disk imager, select `full-pico-sd.img` and the spare microSD card. Write the image and let verification finish.
2. Eject the card. This raw image has no normal filesystem. Decline any prompt to format it.
3. With the Pico powered off, insert the card and reconnect power. Look for the splash screen and development warning without starting the USB loader.
4. If the app starts, [repeat the screen and camera checks](PICO-TEST.md#screen). If it stays black, disconnect power, remove the card and [return to USB boot](PICO-FIRMWARE.md#load-over-usb).
