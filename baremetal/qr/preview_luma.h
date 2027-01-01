// SPDX-License-Identifier: MIT
#pragma once

// In 640x480 output coordinates. A zero width disables tracking.
typedef struct {
    unsigned x, y, width, height, inverted;
} PreviewWindow;

typedef struct {
    PreviewWindow window;
    unsigned local;
} PreviewHint;

#ifdef __cplusplus
#include <cstdint>
#include <cstring>

namespace preview_luma {
// A contiguous 8-byte request on the uncached camera DMA mapping.
// GCC splits the ordinary memcpy into two separate word transactions.
inline uint64_t load_pair(const uint8_t* src) {
    uint64_t value;
#if defined(__arm__) && defined(__ARM_ARCH_7A__)
    asm volatile("ldrd %Q0, %R0, [%1]" : "=&r"(value) : "r"(src) : "memory");
#else
    std::memcpy(&value, src, 8);
#endif
    return value;
}

// The camera mapping is normal uncached RAM. Load eight words per
// transaction instead of stalling on every pixel pair. Both addresses
// are 8-byte aligned, count is a multiple of eight and the buffers do
// not overlap. Handle the last partial block without reading past it.
inline void copy_row(const uint8_t* src, uint8_t* dst, unsigned count, bool inverted = false) {
    unsigned i = 0;
#if defined(__arm__) && defined(__ARM_ARCH_7A__)
    if (!inverted) {
        for (; i + 32 <= count; i += 32) {
            asm volatile(
                "ldmia %0, {r2-r6, r8-r10}\n"
                "stmia %1, {r2-r6, r8-r10}"
                : : "r"(src + i), "r"(dst + i)
                : "r2", "r3", "r4", "r5", "r6", "r8", "r9", "r10", "memory");
        }
    }
#endif
    const uint64_t mask = inverted ? UINT64_MAX : 0;
    for (; i < count; i += 8) {
        const uint64_t pixels = load_pair(src + i) ^ mask;
        std::memcpy(__builtin_assume_aligned(dst + i, 8), &pixels, 8);
    }
}

// Pack only complete, aligned DMA transactions. The caller provides
// a word-aligned scratch area large enough for a whole luma plane.
inline bool crop(const uint8_t* image, uint8_t* dst, PreviewWindow window) {
    const auto [x, y, w, h, inverted] = window;
    if (x >= 640 || y >= 480 || w < 40 || h < 40 || w > 640-x || h > 480-y
        || ((x | w | reinterpret_cast<uintptr_t>(image) | reinterpret_cast<uintptr_t>(dst)) & 7))
        return false;
    for (unsigned row = 0; row < h; ++row)
        copy_row(image + (y + row) * 640 + x, dst + row * w, w, inverted);
    return true;
}

// Reduce packed 640x480 luma to a separate, word-aligned 320x240 image.
// Only camera DMA passes bin2=true. Ordinary frames, including arbitrary
// slices, retain the even-row/even-column point samples.
inline void reduce(const uint8_t* image, uint8_t* data, bool bin2, uint8_t* rows = nullptr) {
    for (unsigned y = 0; y < 240; ++y) {
        const auto* row = image + y * 1280;
        // Optional aligned 1280-byte scratch belongs to the wiped luma
        // allocation. Only copy the even row when dropping odd samples.
        if (rows && !((reinterpret_cast<uintptr_t>(row) | reinterpret_cast<uintptr_t>(rows)) & 7)) {
            copy_row(row, rows, bin2 ? 1280 : 640);
            row = rows;
        }
        auto* dst = data + y * 320;
        if (bin2 && (reinterpret_cast<uintptr_t>(row) & 7) == 0) {
            // Two adjacent rows, four disjoint 2x2 means at a time.
            // The little-endian lanes cannot carry (max 4*255+2).
            const auto* src = static_cast<const uint8_t*>(__builtin_assume_aligned(row, 8));
            auto pair = [](uint32_t a, uint32_t b) __attribute__((always_inline)) -> uint16_t {
                constexpr uint32_t mask = 0x00ff00ff;
                uint32_t sum = (a & mask) + ((a >> 8) & mask)
                    + (b & mask) + ((b >> 8) & mask) + 0x00020002;
                return ((sum >> 2) & 255) | ((sum >> 10) & 0xff00);
            };
            for (unsigned x = 0; x < 320; x += 4) {
                const uint64_t a = load_pair(src + 2 * x);
                const uint64_t b = load_pair(src + 2 * x + 640);
                const uint32_t pixels = pair(a, b)
                    | (uint32_t(pair(a >> 32, b >> 32)) << 16);
                std::memcpy(__builtin_assume_aligned(dst + x, 4), &pixels, 4);
            }
        } else if (bin2) {
            // Keep the scalar fallback correct even for an unaligned view.
            for (unsigned x = 0; x < 320; ++x) {
                const auto* p = row + 2 * x;
                dst[x] = (p[0] + p[1] + p[640] + p[641] + 2) >> 2;
            }
        } else if ((reinterpret_cast<uintptr_t>(row) & 7) == 0) {
            const auto* src = static_cast<const uint8_t*>(__builtin_assume_aligned(row, 8));
            for (unsigned x = 0; x < 320; x += 4) {
                const uint64_t pixels = load_pair(src + 2 * x);
                dst[x] = pixels;
                dst[x + 1] = pixels >> 16;
                dst[x + 2] = pixels >> 32;
                dst[x + 3] = pixels >> 48;
            }
        } else if ((reinterpret_cast<uintptr_t>(row) & 3) == 0) {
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
}
// Compare a 2x2-binned pixel with the mean of a clipped square.
// The two readers use different window sizes and noise margins.
// Column sums are bounded by 21 * 255. No divisions are needed.
// The caller clears input, output and column scratch after each attempt.
inline void local_threshold(const uint8_t* input, uint8_t* output, uint16_t* columns, bool confirm) {
    constexpr unsigned w = 320, h = 240;
    const unsigned r = confirm ? 10 : 9;
    const unsigned bias = confirm ? 1 : 0;
    for (unsigned x = 0; x < w; ++x) {
        unsigned sum = 0;
        for (unsigned y = 0; y < r; ++y) sum += input[y * w + x];
        columns[x] = sum;
    }
    auto extent = [r](unsigned p, unsigned limit) {
        return (p + r < limit ? p + r + 1 : limit) - (p > r ? p - r : 0);
    };
    for (unsigned y = 0; y < h; ++y) {
        if (y + r < h)
            for (unsigned x = 0; x < w; ++x) columns[x] += input[(y+r) * w + x];
        if (y > r)
            for (unsigned x = 0; x < w; ++x) columns[x] -= input[(y-r-1) * w + x];
        unsigned sum = 0;
        for (unsigned x = 0; x < r; ++x) sum += columns[x];
        for (unsigned x = 0; x < w; ++x) {
            if (x + r < w) sum += columns[x+r];
            if (x > r) sum -= columns[x-r-1];
            unsigned i = y * w + x;
            output[i] = (input[i] + bias) * extent(x, w) * extent(y, h) < sum ? 0 : 255;
        }
    }
}
} // namespace preview_luma
#endif
