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
    private static void install(Simulator sim, String name, Class<? extends Applet> applet) throws Exception {
        byte[] aid = name.getBytes("US-ASCII");
        byte[] params = new byte[aid.length + 3];
        params[0] = (byte)aid.length;
        System.arraycopy(aid, 0, params, 1, aid.length);
        sim.installApplet(new AID(aid, (short)0, (byte)aid.length), applet,
                          params, (short)0, (byte)params.length);
    }

    private static void exchange(Simulator sim, String label, String[] commands, int... indices) {
        sim.reset();
        for (int i : indices) {
            byte[] request = DatatypeConverter.parseHexBinary(commands[i]);
            byte[] reply = sim.transmitCommand(request);
            int size = reply.length - 2;
            if (size < 0) throw new AssertionError("No status word");
            // Preserve length, version header and status word only.
            Arrays.fill(reply, i == 5 ? Math.min(4, size) : 0, size, (byte)0);
            System.out.println("REPLY " + label + " " + i + " " + DatatypeConverter.printHexBinary(reply));
        }
    }

    public static void main(String[] commands) throws Exception {
        if (commands.length != 6) throw new AssertionError();
        for (int mask = 1; mask <= 3; mask++) {
            Simulator sim = new Simulator();
            if ((mask & 1) != 0) install(sim, "SeedKeeper", SeedKeeper.class);
            if ((mask & 2) != 0) install(sim, "SatoChip", Satochip.class);
            exchange(sim, mask + "-scan", commands, 0, 1, 2, 3);
            if ((mask & 1) != 0) exchange(sim, mask + "-SeedKeeper", commands, 0, 5);
            if ((mask & 2) != 0) exchange(sim, mask + "-Satochip", commands, 4, 5);
        }
    }
}
