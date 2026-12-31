// SPDX-License-Identifier: MIT
// Host equivalents of the firmware callbacks used by ui/bridge.cpp.
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>

static uint8_t frame[320 * 240 * 2];
extern "C" const uint8_t *sim_frame() { return frame; }
extern "C" uint32_t bm_ticks_ms() {
    using namespace std::chrono;
    static const auto start = steady_clock::now();
    return duration_cast<milliseconds>(steady_clock::now() - start).count();
}
extern "C" int bm_ui_flush(unsigned x, unsigned y, unsigned w, unsigned h,
                            const uint8_t *data, unsigned len, int) {
    if (x >= 320 || y >= 240 || w > 320-x || h > 240-y || len != w*h*2) return -1;
    for (unsigned i = 0; i < h; ++i)
        memcpy(frame + ((y+i)*320+x)*2, data+i*w*2, w*2);
    return 0;
}
extern "C" void bm_ui_fatal() { std::abort(); }
extern "C" int bm_ui_dma(unsigned) { return -1; }
extern "C" int bm_ui_scan_convert(const uint8_t *, size_t, uint8_t *, size_t) { return -1; }
