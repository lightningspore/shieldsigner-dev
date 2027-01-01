// SPDX-License-Identifier: MIT
// ZXing is Apache-2.0; its unchanged sources/license remain in the pinned cache.
#include "ReadBarcode.h"
#include "preview_luma.h"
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
                             uint8_t* output, unsigned capacity, unsigned quick, unsigned bin2) noexcept {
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
            preview_luma::reduce(image, data, bin2);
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
