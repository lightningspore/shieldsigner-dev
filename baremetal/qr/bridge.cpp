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
// Only track a QR that needed the native-resolution fallback. Window
// coordinates are in sensor output pixels. No image or payload is retained.
void remember(PreviewWindow& window, const ZXing::Position& points) {
    int left = 640, right = 0, top = 480, bottom = 0;
    for (const auto& p : points) {
        int px = int(window.x) + std::clamp(int(p.x), 0, int(window.width));
        int py = int(window.y) + std::clamp(int(p.y), 0, int(window.height));
        left = std::min(left, px);
        right = std::max(right, px);
        top = std::min(top, py);
        bottom = std::max(bottom, py);
    }
    int margin = std::max(24, std::max(right - left, bottom - top) / 10);
    left = std::max(0, left - margin) & ~7;
    top = std::max(0, top - margin) & ~7;
    right = std::min(640, right + margin + 7) & ~7;
    bottom = std::min(480, bottom + margin + 7) & ~7;
    window.x = left;
    window.y = top;
    window.width = right - left;
    window.height = bottom - top;
}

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
                             uint8_t* output, unsigned capacity, unsigned quick, unsigned bin2,
                             PreviewWindow* window) noexcept {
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
            auto fast = options;
            fast.setTryHarder(false).setTryInvert(false).setTryDownscale(false);
            // The scanner grants at most two fast-only attempts after a
            // hit. A gap, a new session or an exhausted budget forces a
            // complete search again, including the uncropped fallback.
            if (window && quick && preview_luma::crop(image, data, *window)) {
                scratch.used = window->width * window->height;
                const ZXing::ImageView view{data, int(window->width), int(window->height), ZXing::ImageFormat::Lum};
                auto tracked = ZXing::ReadBarcode(view, fast);
                if (tracked.isValid()) remember(*window, tracked.position());
                return tracked;
            }
            constexpr unsigned plane = 320 * 240;
            scratch.used = plane + (window ? 1280 : 0);
            preview_luma::reduce(image, data, bin2, window ? data + plane : nullptr);
            auto result = ZXing::ReadBarcode(ZXing::ImageView{data, 320, 240, ZXing::ImageFormat::Lum}, fast);
            if (result.isValid() || quick) return result;
            scratch.used = width * height;
            if (!window || !preview_luma::crop(image, data, {0, 0, 640, 480, 0}))
                std::memcpy(data, image, scratch.used);
            auto full = ZXing::ReadBarcode(ZXing::ImageView{data, 640, 480, ZXing::ImageFormat::Lum}, options);
            if (window && full.isValid()) {
                *window = {0, 0, width, height, full.isInverted()};
                remember(*window, full.position());
            }
            return full;
        };
        auto result = read();
        if (!result.isValid()) return 0;
        const auto& bytes = result.bytes();
        if (bytes.size() > capacity) return -2;
        std::copy(bytes.begin(), bytes.end(), output);
        return static_cast<int>(bytes.size()) + 1;
    } catch (...) { return -1; }
}
