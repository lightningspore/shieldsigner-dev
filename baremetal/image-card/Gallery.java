// SPDX-License-Identifier: MIT
package shieldsigner.gallery;
import javacard.framework.*;

// Public picture only. One sequential upload, no overwrite command.
public final class Gallery extends Applet {
    private static final short SIZE = 9680;
    private final byte[] pixels = new byte[SIZE];
    private short next;

    public static void install(byte[] data, short offset, byte length) {
        new Gallery().register();
    }

    public void process(APDU apdu) {
        if (selectingApplet()) return;
        byte[] b = apdu.getBuffer();
        if (b[0] != (byte)0x80) ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        short pos = Util.getShort(b, (short)2);
        if (pos < 0 || pos > SIZE - 80) ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        switch (b[1]) {
        case 0x30:
            if (next != SIZE) ISOException.throwIt((short)0x6A88);
            if (apdu.setOutgoing() < 80) ISOException.throwIt((short)0x6C50);
            apdu.setOutgoingLength((short)80);
            apdu.sendBytesLong(pixels, pos, (short)80);
            return;
        case 0x40:
            if (pos != next) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            if (apdu.setIncomingAndReceive() != 80 || apdu.getIncomingLength() != 80)
                ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            // Incomplete pictures are invisible. Advance only after the copy.
            Util.arrayCopyNonAtomic(b, ISO7816.OFFSET_CDATA, pixels, pos, (short)80);
            next = (short)(pos + 80);
            return;
        default:
            ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
        }
    }
}
