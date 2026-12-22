# Pocket Dungeon checkpoint applet

The standalone applet stores one public checkpoint. Any reader can read or
replace it. Use a dedicated game card. No secrets or wallet information belong
here. The current Pico game runs independently in RAM.

Build and run the simulator checks from this directory with JDK 8,
[Java Card SDK 3.0.3](https://github.com/martinpaljak/oracle_javacard_sdks/tree/b8a59c0e76454a0c8542dc49cd8b442fa6fd100c/jc303_kit)
and com.klinec jcardsim 3.0.5.11. Use absolute paths.

```sh
JC_HOME=/path/to/jc303_kit JCARDSIM=/path/to/jcardsim.jar \
  mise exec java@zulu-8 -- sh build.sh /tmp/dungeon-build
```

The converter produces shieldsigner/dungeon/javacard/dungeon.cap under the
output directory. The simulator tests the compiled Java classes. This build
never contacts the reader or installs anything.

Select applet F0535344470101 before using the following commands.

| Command | Result |
| --- | --- |
| 80 10 00 00 03 | Three checkpoint bytes and 9000, or 6A88 for no save |
| 80 20 00 00 03 floor hp gems | 9000 after replacement, 6A80 for invalid values |

Save on entry to a fresh floor before collecting items. Floor is 1–3, health
1–5 and gems 0–3 per completed floor. On resume rebuild the starting map
and restore those counters. Never send game commands after a failed SELECT.

## Physical test on 2026-12-21

The reworked full-size Pico with the presence bypass and explicit 3 V
activation authenticated with GlobalPlatformPro's development configuration.
The 3.0.5u4 build returned 6438 on the second LOAD. The 3.0.3 build loaded
and installed successfully without changing card management keys.
Installed CAP SHA-256 is
`48edd7d7b567481899fba312dda804918dd1d19a9e368b43ca34a5e8d0a55ae3`.

The first read returned 6A88. Writing 03 05 06 returned 9000.
Readback matched after cycling slot power and again after restoring the
restricted RAM firmware. The temporary provisioning transport was removed.
Use [the checkpoint reader](../micropython/full_pico_checkpoint.py) with the
card seated. USB evidence 20261222T062242.317875Z records the final read and
inactive state. This test covers one development card only.
