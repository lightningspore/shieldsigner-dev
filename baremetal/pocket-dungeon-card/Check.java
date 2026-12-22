import com.licel.jcardsim.base.Simulator;
import javacard.framework.AID;
import shieldsigner.dungeon.Dungeon;
import java.util.Arrays;
import javax.xml.bind.DatatypeConverter;

class Check {
    static Simulator sim = new Simulator();
    static byte[] hex(String s) { return DatatypeConverter.parseHexBinary(s); }
    static void check(String command, String expected) {
        byte[] result = sim.transmitCommand(hex(command));
        if (!Arrays.equals(result, hex(expected)))
            throw new AssertionError(command + " returned " + DatatypeConverter.printHexBinary(result));
    }
    public static void main(String[] args) {
        AID aid = new AID(hex("F0535344470101"), (short)0, (byte)7);
        sim.installApplet(aid, Dungeon.class);
        if (!sim.selectApplet(aid)) throw new AssertionError();
        check("8010000003", "6A88");
        check("8020000003020403", "9000");
        sim.reset();
        if (!sim.selectApplet(aid)) throw new AssertionError();
        check("8010000003", "0204039000");
        check("8020000003020404", "6A80");
        check("80200000020305", "6700");
        check("8020000003030006", "6A80");
        check("8010000003", "0204039000");
        check("8020000003030506", "9000");
        check("8010000003", "0305069000");
        System.out.println("PASS checkpoint reset, validation and overwrite");
    }
}
