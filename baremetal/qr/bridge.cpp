// SPDX-License-Identifier: MIT
// ZXing is Apache-2.0. The pinned sources and their notices stay upstream.
#include "ReadBarcode.h"
#include <algorithm>
#include <cstdint>

// One synchronous, non-retaining call. Keep the C ABI in sync with src/qr/mod.rs.
struct Detection {
    int32_t xy[8];
    uint32_t inverted;
    uint32_t format;
};
static_assert(sizeof(Detection) == 40);

// A return of zero is a miss. A positive value is payload length plus one,
// so a valid empty code is distinct. Exceptions never cross into Rust.
extern "C" int bm_zxing_read(const uint8_t* image, unsigned width, unsigned height,
                            unsigned mode, uint8_t* output, unsigned capacity,
                            Detection* info) noexcept {
    if (!image || !output || !info || !width || !height || width > 640 || height > 480 || mode > 3)
        return -1;
    try {
        using Format = ZXing::BarcodeFormat;
        using Binarizer = ZXing::Binarizer;
        const bool full = mode == 0, binary = mode == 2, global = mode == 3;
        auto options = ZXing::ReaderOptions()
            .setFormats(binary ? Format::QRCodeModel2 : Format::QRCode)
            .setTryRotate(true).setTryHarder(full || global).setTryInvert(full || global)
            .setTryDownscale(full)
            .setBinarizer(binary ? Binarizer::FixedThreshold :
                          global ? Binarizer::GlobalHistogram : Binarizer::LocalAverage);
        auto result = ZXing::ReadBarcode(
            ZXing::ImageView{image, int(width), int(height), ZXing::ImageFormat::Lum}, options);
        if (!result.isValid()) return 0;
        const auto& bytes = result.bytes();
        if (bytes.size() > capacity) return -2;
        unsigned i = 0;
        for (const auto& point : result.position()) {
            info->xy[i++] = point.x;
            info->xy[i++] = point.y;
        }
        info->inverted = result.isInverted();
        const auto format = result.format();
        // ZXing reports standard Model 1 and Model 2 as the QRCode family.
        info->format = format == Format::MicroQRCode ? 2 : format == Format::RMQRCode ? 3 : 1;
        std::copy(bytes.begin(), bytes.end(), output);
        return int(bytes.size()) + 1;
    } catch (...) {
        return -1;
    }
}
