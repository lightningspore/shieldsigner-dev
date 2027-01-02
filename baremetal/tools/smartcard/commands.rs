// SPDX-License-Identifier: MIT
//! Send the exact discovery and status APDUs to a host-only Java simulator.
#[path = "../../src/sec1210/command.rs"]
mod command;

fn main() {
    for op in [0x310, 0x311, 0x302, 0x314, 0x315, 0x312] {
        let mut buf = [0; command::MAX_TX];
        let packet = command::encode(op, 1, &mut buf).unwrap();
        // Strip the 12-byte serial header, 3-byte T=1 header and both LRCs.
        for b in &packet[15..packet.len() - 2] {
            print!("{b:02x}");
        }
        println!();
    }
}
