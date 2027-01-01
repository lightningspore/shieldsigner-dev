// SPDX-License-Identifier: MIT
// Only simulated peripherals cross this boundary. Firmware owns every screen.
const revision = self.location.search;
importScripts('signer.js' + revision);
const queue = [];
let active = 0, since = 0, polls = 0, luma;
let slot = 0;
self.onmessage = ({data}) => {
  if (Number.isInteger(data.card) && data.card >= 0 && data.card <= 3) {
    // Count even a fast eject/reinsert of the same card as a new connection.
    slot = (((slot & ~3) + 4) & 0x3ffffffc) | data.card;
  }
  if (data.key && queue.length < 10) queue.push(data.key);
  if (data.luma?.length === 320 * 240) luma = data.luma;
};

function buttons() {
  // Preserve a debounced press and release, including on slower camera polls.
  const now = performance.now();
  polls++;
  if (polls >= 3 && now - since >= 36 && (active || queue.length)) {
    active = active ? 0 : queue.shift();
    since = now;
    polls = 0;
  }
  return active;
}

// A fixed, public texture translated across the sensor on each exposure.
// A camera aimed at a static subject still produces distinct frames. Deliberately
// repeatable test pixels, never a source of secure entropy.
const grain = new Uint8Array(65536);
for (let i = 0; i < grain.length; i++) {
  const x = Math.imul(i, 0x9e3779b1);
  grain[i] = (x ^ (x >>> 11) ^ (x >>> 21)) & 31;
}
let phase = 0;
function capture(memory, start) {
  memory.fill(128, start, start + 460800);
  if (!luma) return;
  phase = (phase + 4051) & 65535;
  for (let y = 0; y < 240; y++) {
    let dst = start + y * 1280;
    for (let x = 0; x < 320; x++) {
      const i = y * 320 + x;
      const value = Math.min(204, Math.max(16, luma[i] - 16)) + grain[(i + phase) & 65535];
      memory[dst] = memory[dst+1] = memory[dst+640] = memory[dst+641] = value;
      dst += 2;
    }
  }
}

ShieldSigner({
  locateFile: name => name + revision,
  buttons, capture, slot: () => slot,
  onAbort: () => postMessage({stopped: true}),
}).catch(() => postMessage({stopped: true}));
