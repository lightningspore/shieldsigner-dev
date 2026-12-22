// SPDX-License-Identifier: MIT
package shieldsigner.dungeon;

import javacard.framework.*;

// Public arcade checkpoint only. Never store secrets here.
public final class Dungeon extends Applet {
    private final byte[] save = new byte[3];

    public static void install(byte[] data, short offset, byte length) {
        new Dungeon().register();
    }

    public void process(APDU apdu) {
        if (selectingApplet()) return;
        byte[] b = apdu.getBuffer();
        if (b[ISO7816.OFFSET_CLA] != (byte)0x80)
            ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        if (b[2] != 0 || b[3] != 0)
            ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        switch (b[ISO7816.OFFSET_INS]) {
        case 0x10:
            if (save[0] == 0) ISOException.throwIt((short)0x6A88);
            if (apdu.setOutgoing() < 3) ISOException.throwIt((short)0x6C03);
            apdu.setOutgoingLength((short)3);
            apdu.sendBytesLong(save, (short)0, (short)3);
            return;
        case 0x20:
            if (apdu.setIncomingAndReceive() != 3 || apdu.getIncomingLength() != 3)
                ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            // One-based floor, health, gems earned on previous floors.
            if (b[5] < 1 || b[5] > 3 || b[6] < 1 || b[6] > 5 ||
                b[7] < 0 || b[7] > (short)((b[5] - 1) * 3))
                ISOException.throwIt(ISO7816.SW_WRONG_DATA);
            // Java Card arrayCopy updates persistent storage atomically.
            Util.arrayCopy(b, ISO7816.OFFSET_CDATA, save, (short)0, (short)3);
            return;
        default:
            ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
        }
    }
}
