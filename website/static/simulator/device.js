// SPDX-License-Identifier: MIT
// Only simulated peripherals cross this boundary. Firmware owns every screen.
const revision = self.location.search;
importScripts('signer.js' + revision);
const queue = [];
let active = 0, since = 0, polls = 0, luma;
self.onmessage = ({data}) => {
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

function capture(memory, start) {
  memory.fill(128, start, start + 460800);
  if (!luma) return;
  for (let y = 0; y < 240; y++) {
    let dst = start + y * 1280;
    for (let x = 0; x < 320; x++) {
      const value = luma[y * 320 + x];
      memory[dst] = memory[dst+1] = memory[dst+640] = memory[dst+641] = value;
      dst += 2;
    }
  }
}

ShieldSigner({
  locateFile: name => name + revision,
  buttons, capture,
  onAbort: () => postMessage({stopped: true}),
}).catch(() => postMessage({stopped: true}));
