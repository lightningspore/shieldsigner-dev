// SPDX-License-Identifier: MIT
// Host only. In-memory jCardSim instances, no terminal or PC/SC provider.
import com.licel.jcardsim.base.Simulator;
import javacard.framework.AID;
import javacard.framework.Applet;
import java.util.Arrays;
import javax.xml.bind.DatatypeConverter;
import org.seedkeeper.applet.SeedKeeper;
import org.satochip.applet.Satochip;

public class Probe {
    private static void check(String name, Class<? extends Applet> applet, int[] indices,
                              String[] commands) throws Exception {
        Simulator sim = new Simulator();
        byte[] aid = name.getBytes("US-ASCII");
        byte[] params = new byte[aid.length + 3];
        params[0] = (byte)aid.length;
        System.arraycopy(aid, 0, params, 1, aid.length);
        sim.installApplet(new AID(aid, (short)0, (byte)aid.length), applet,
                          params, (short)0, (byte)params.length);
        for (int i : indices) {
            byte[] request = DatatypeConverter.parseHexBinary(commands[i]);
            byte[] reply = sim.transmitCommand(request);
            int size = reply.length - 2;
            if (size < 0) throw new AssertionError("No status word");
            // Preserve length, version header and status word only.
            Arrays.fill(reply, i < 2 ? 0 : Math.min(4, size), size, (byte)0);
            System.out.println("REPLY " + name + " " + i + " " + DatatypeConverter.printHexBinary(reply));
        }
    }

    public static void main(String[] commands) throws Exception {
        if (commands.length != 4) throw new AssertionError();
        check("SeedKeeper", SeedKeeper.class, new int[] {0, 2}, commands);
        check("SatoChip", Satochip.class, new int[] {0, 1, 3}, commands);
    }
}
