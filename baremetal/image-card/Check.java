import com.licel.jcardsim.base.Simulator;
import javacard.framework.AID;
import shieldsigner.gallery.Gallery;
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
        AID aid = new AID(hex("F05353494D0101"), (short)0, (byte)7);
        sim.installApplet(aid, Gallery.class);
        if (!sim.selectApplet(aid)) throw new AssertionError();
        check("8030000050","6A88");
        check("804000500100","6985");
        check("804000000100","6700");
        for (int i=0;i<121;i++) {
            String data=String.format("%0160x",i+1);
            check(String.format("8040%04X50",80*i)+data,"9000");
            if(i<120) check("8030000050","6A88");
        }
        sim.reset();
        if(!sim.selectApplet(aid)) throw new AssertionError();
        check("804000000100","6985");
        for(int i=0;i<121;i++)
            check(String.format("8030%04X50",80*i),String.format("%0160x9000",i+1));
        System.out.println("PASS complete image readback, reset, bounds and overwrite protection");
    }
}
