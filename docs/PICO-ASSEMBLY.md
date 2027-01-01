# Fit the display and Luckfox Pico

Your PCB arrives with the buttons, card socket and two rows of pins already fitted. **Install the display first.** Once the Pico is in place, it covers the back of the display connector.

## Gather the parts {#parts}

- One assembled ShieldSigner board for the full-size Pico
- One 2.8-inch HOTHMI display, **HTM-TFT028A16-SPI** without touch, and its eight-pin 2.54 mm connector
- Four M2.5 display supports and matching screws
- One full-size Luckfox Pico without headers and two Harwin **M20-7822042** socket strips
- One SC3336 camera with its ribbon cable
- Soldering iron, solder, flux, a small screwdriver and a multimeter

The board has pins, so the Pico needs **sockets** underneath. If both parts have pins sticking out, stop before soldering. The proposed removable sockets still need a physical fit test. [See the header mismatch on the first batch](../variants/full-size-pico/ERRATA.md).

## Fit the screen {#display}

[![Front of the board with five buttons on the left, three on the right and the display connector between them](../variants/full-size-pico/manufacturing/assembly-factory-front.png)](../variants/full-size-pico/manufacturing/assembly-factory-front.png)

1. Disconnect power. Place the board with the five-button group on your left.
2. Set the display on its four supports, screen facing you. Its connector goes in the **short row marked J701** beside the left buttons. Leave the longer row empty.
3. Check that the mounting holes line up, the screen sits flat and the connector covers the whole short row. Keep the factory jumper settings. If the parts won’t line up, stop and check the display model.
4. Solder the connector from the back. Inspect the joints for solder bridges, then secure the screen evenly without flexing it.

## Fit the Pico {#pico}

[![Back of the carrier with the Pico at the right, USB at the top and camera connector below](../variants/full-size-pico/assembly-back.png)](../variants/full-size-pico/assembly-back.png)

1. Turn the board over. Dry-fit the two socket strips under the Pico with their openings toward the carrier. Both rows should mate without force. Check that the display solder joints clear the Pico.
2. Remove the Pico and solder the aligned sockets to its underside. Inspect the joints and check for supply shorts before applying power.
3. Point the Pico’s USB port toward the **USB END** arrow. The microSD slot faces you. Press evenly on both sides until seated. Check that no pins stick out beyond either end of the sockets.

## Connect the camera

With the power still off, open the camera connector latch on the Pico. Slide the ribbon in squarely with its exposed contacts facing the connector contacts. Close the latch and leave a gentle loop so the cable can move without pulling.

You’re ready to [test the board before closing the case](PICO-TEST.md). If you’re using a different display or investigating a fault, see the [connector drawings](../variants/full-size-pico/PINOUT-REVIEW.md).
