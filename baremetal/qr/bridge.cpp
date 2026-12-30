// SPDX-License-Identifier: MIT
// ZXing is Apache-2.0; its unchanged sources/license remain in the pinned cache.
#include "ReadBarcode.h"
#include <algorithm>
#include <cstdint>
#include <new>
#include <cstring>
#include <memory>

// The ISP writes uncached DMA memory. Copy once for cache-friendly random
// access and clear the private copy on every return, including exceptions.
namespace {
struct Luma {
    std::unique_ptr<uint8_t[]> bytes{new uint8_t[640 * 480]};
    unsigned used = 0;
    ~Luma() {
        volatile uint8_t* p = bytes.get();
        for (unsigned i = 0; i < used; ++i) p[i] = 0;
    }
};
}
// Return -1 on invalid arguments/error, -2 on oversize output, 0 on no code,
// or payload length + 1 (therefore a valid empty QR is distinguishable).
extern "C" int bm_qr_decode(const uint8_t* image, unsigned width, unsigned height,
                             uint8_t* output, unsigned capacity, unsigned quick) noexcept {
    if (!image || !output || !width || !height || width > 640 || height > 480)
        return -1;
    try {
        auto options = ZXing::ReaderOptions().setFormats(ZXing::BarcodeFormat::QRCode)
            .setTryHarder(true).setTryRotate(true).setTryInvert(true)
            .setBinarizer(ZXing::Binarizer::LocalAverage);
        auto read = [&]() {
            if (width != 640 || height != 480)
                return ZXing::ReadBarcode(ZXing::ImageView{image, int(width), int(height), ZXing::ImageFormat::Lum}, options);
            Luma scratch;
            auto* data = scratch.bytes.get();
            scratch.used = 320 * 240;
            // Each uncached camera load has a substantial fixed cost. Use
            // aligned little-endian words on the Pico, preserving exactly
            // the same even columns as the byte path for sliced buffers.
            for (unsigned y = 0; y < 240; ++y) {
                const auto* row = image + y * 1280;
                auto* dst = data + y * 320;
                if ((reinterpret_cast<uintptr_t>(row) & 3) == 0) {
                    const auto* src = static_cast<const uint8_t*>(__builtin_assume_aligned(row, 4));
                    for (unsigned x = 0; x < 320; x += 4) {
                        uint32_t a, b;
                        std::memcpy(&a, src + 2 * x, 4);
                        std::memcpy(&b, src + 2 * x + 4, 4);
                        dst[x] = a;
                        dst[x + 1] = a >> 16;
                        dst[x + 2] = b;
                        dst[x + 3] = b >> 16;
                    }
                } else {
                    for (unsigned x = 0; x < 320; ++x) dst[x] = row[x * 2];
                }
            }
            auto fast = options;
            fast.setTryHarder(false).setTryInvert(false).setTryDownscale(false);
            auto result = ZXing::ReadBarcode(ZXing::ImageView{data, 320, 240, ZXing::ImageFormat::Lum}, fast);
            if (result.isValid() || quick) return result;
            scratch.used = width * height;
            std::memcpy(data, image, scratch.used);
            return ZXing::ReadBarcode(ZXing::ImageView{data, 640, 480, ZXing::ImageFormat::Lum}, options);
        };
        auto result = read();
        if (!result.isValid()) return 0;
        const auto& bytes = result.bytes();
        if (bytes.size() > capacity) return -2;
        std::copy(bytes.begin(), bytes.end(), output);
        return static_cast<int>(bytes.size()) + 1;
    } catch (...) { return -1; }
}
