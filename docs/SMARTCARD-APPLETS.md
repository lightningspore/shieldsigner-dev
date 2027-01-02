# Smartcard applets

An applet is a program that runs inside a Java Card. Our test card runs two wallet applets and two more that store a movie and a picture.

## SeedKeeper

**Keep a backup.** [SeedKeeper](https://github.com/Toporin/Seedkeeper-Applet) stores secrets behind a PIN. When you load a seed, the signer receives it and does the signing.

The Pico reads status only. In the simulator, load a public 12-word seed or save a second test seed.

## Satochip

**Sign on the card.** [Satochip](https://github.com/Toporin/SatochipApplet) can derive keys and sign a transaction inside the chip. A compatible signer requests a signature without asking for the private key.

The Pico reads status only. In the simulator, check a fingerprint or export a testnet account public key.

## Cinema

**Play a 12-second movie.** Cinema stores Ocean as a set of small images and instructions for moving them. The whole clip fits in 24,000 bytes.

On the Pico, choose **Play Movie**. Playback starts from RAM after the slot powers off. KEY1 pauses or resumes. OK or Left exits.

## Gallery

**Show a picture.** Gallery stores Moon as a 160 × 120 image with a 16-color palette. The whole file takes 9,680 bytes, including the palette and header.

On the Pico, choose **View Picture**. The display doubles each pixel to fill the 320 × 240 screen. OK or Left exits.

## On the Pico

These screens come from the full-size Luckfox Pico running the development build on January 2, 2027. We tested one reworked board with a card-detect bypass. **Use public test data only.**

![Java Card menu listing both wallets, Play Movie, View Picture and Card Info](../baremetal/docs/images/smartcard-menu.png)
![SeedKeeper protocol 0.2, applet 0.1, not set up, slot off](../baremetal/docs/images/smartcard-seedkeeper.png)
![Satochip protocol 0.12, applet 0.5, not set up, slot off](../baremetal/docs/images/smartcard-satochip.png)

1. Insert the test card and open **Tools → Smartcard Tools**. This board checks the slot on request. After a swap, choose **Check Again**.
2. Choose **SeedKeeper** or **Satochip** to see its versions and setup state. Both say **Not set up** because we installed the programs and left the wallets empty.
3. Keep the card seated until **Slot off** appears or the movie or picture starts. If you see **Power unknown**, leave the card in place and choose **Retry Power Off**. If that fails, disconnect power before removing it.

The Pico app can check wallet status and read the two public demos. It cannot install applets, initialize wallets, read seeds or sign with a card. Our [bench record](../baremetal/docs/app/smartcard.md) covers the reads and shutdown tests. [PCB-003 and PCB-005](../variants/full-size-pico/ERRATA.md) explain the remaining hardware issues.

## Which wallet fits the job?

| Question | SeedKeeper | Satochip |
| --- | --- | --- |
| What would I use it for? | Save and retrieve a seed, passphrase or descriptor. | Keep a signing key on the card and request signatures. |
| Where does signing happen? | On the device that loads the seed. | On the card in a supported signing workflow. |
| When does the host see the seed? | When it saves or loads the seed in plain form. | When it supplies the seed during import. Routine signing needs no seed export. |
| What did this card report? | Protocol 0.2 · applet 0.1 | Protocol 0.12 · applet 0.5 |

**Both applets share one chip.** They do not automatically copy seeds to each other. Lose the card and you lose access to both. Keep an [independent recovery plan](WALLET-BACKUPS.md).

## Try a virtual card

In the [simulator](/simulator/), choose a card before opening **Tools → Smartcard Tools**. If Tools is already open, close and reopen it. SeedKeeper starts with the 12-word SeedQR. Satochip uses the 24-word test seed. Choose **Blank Java Card** to see a card with no wallet applet.

The browser uses public fixtures and skips PINs. Ejecting a card keeps its changes for this session. Restarting or reloading resets all three virtual cards. The browser never talks to a physical reader.

## What installation changes

A blank Java Card needs a compatible chip, enough memory and permission to install software. A retail card may already contain an applet and may restrict changes. The Pico socket uses metal contacts. It has no NFC reader.

- **CAP file** means the compiled package you install. We checked the [pinned SHA-256 list](https://github.com/3rdIteration/seedsigner/blob/3e87710066b7aa65ef4e46965605ede9e7202c00/javacard-cap/javacard-cap.sha256) and used `SeedKeeper-0.2-official.cap` without NDEF and `SatoChip-0.12-official.cap` in a separate bench session.
- **Application identifier (AID)** is the name the reader selects. The chip can answer to several names. A successful selection alone cannot prove the card’s origin.
- **Management keys** authorize changes to installed software. An **applet PIN** controls access to that applet after setup. Neither is a wallet seed. Avoid guessing credentials or resetting a card to troubleshoot a read.
- **Protocol version** tells the host how to communicate. **Applet version** identifies the implementation. The two numbers can differ, as the [status fields](https://github.com/Toporin/pysatochip/blob/0b95382ec388ae3778968681da096997b7055cf3/pysatochip/CardConnector.py#L520-L558) on both screens show.

After cycling card power we read both statuses and verified every byte of Ocean and Moon against the original files. The SeedKeeper installation used the 8 KB storage option. That allocation says nothing about the total free space on the chip.

## Other applets in the upstream bundle

The [upstream applet guide](https://github.com/3rdIteration/seedsigner/blob/3e87710066b7aa65ef4e46965605ede9e7202c00/docs/javacard_applets.md) also lists these packages. We have not tested them on this Pico.

| Applet | Purpose |
| --- | --- |
| SeedKeeper + NDEF | Adds an NFC tag companion for compatible dual-interface cards. |
| Satodime | Holds bearer keys in slots that can be sealed and unsealed. |
| Keycard | Supports a separate wallet protocol for storing keys and signing. |
| Specter-DIY MemoryCard | Stores one recovery phrase behind a PIN. |
| SmartPGP | Handles OpenPGP operations. The bundle includes RSA-2048 and RSA-4096 variants. |
| VivoKey OTP | Generates time-based one-time passwords. |

For the reader wiring and Linux setup, see [Cards & the Linux reader](SMARTCARDS.md). For our own applets, see [Cinema](../baremetal/movie-card/README.md), [Gallery](../baremetal/image-card/README.md) and the separate [Pocket Dungeon save game](../baremetal/pocket-dungeon-card/README.md).
