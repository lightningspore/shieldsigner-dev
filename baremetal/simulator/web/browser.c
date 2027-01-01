// SPDX-License-Identifier: MIT
#include "py/lexer.h"
#include <emscripten.h>
#include <stdlib.h>
#include <string.h>
#include "py/runtime.h"
#include "py/builtin.h"
#include "py/gc.h"
#include "py/cstack.h"
#include "py/mphal.h"
#include "py/mperrno.h"
#include "buffers.h"

unsigned char sim_camera[640 * 480 * 3 / 2] __attribute__((aligned(8)));
unsigned char sim_lcd[320 * 240 * 2];
static mp_obj_t time_ticks(void) { return mp_obj_new_int_from_uint(mp_hal_ticks_ms()); }
static MP_DEFINE_CONST_FUN_OBJ_0(time_ticks_obj, time_ticks);
static mp_obj_t time_sleep(mp_obj_t ms) {
    mp_int_t value = mp_obj_get_int(ms);
    if (value < 0)
        mp_raise_ValueError(MP_ERROR_TEXT("negative delay"));
    mp_hal_delay_ms(value);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(time_sleep_obj, time_sleep);
static const mp_rom_map_elem_t time_globals_table[] = {
    {MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_time)},
    {MP_ROM_QSTR(MP_QSTR_ticks_ms), MP_ROM_PTR(&time_ticks_obj)},
    {MP_ROM_QSTR(MP_QSTR_sleep_ms), MP_ROM_PTR(&time_sleep_obj)}};
static MP_DEFINE_CONST_DICT(time_globals, time_globals_table);
const mp_obj_module_t time_module = {.base = {&mp_type_module},
                                     .globals = (mp_obj_dict_t *)&time_globals};
MP_REGISTER_MODULE(MP_QSTR_time, time_module);

// The low two bits identify the card. A new insertion invalidates open operations.
EM_JS(int, slot_state, (), { return Module['slot'](); });
static mp_obj_t card_state(void) { return MP_OBJ_NEW_SMALL_INT(slot_state()); }
static MP_DEFINE_CONST_FUN_OBJ_0(card_state_obj, card_state);
static const mp_rom_map_elem_t slot_globals_table[] = {
    {MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_card_slot)},
    {MP_ROM_QSTR(MP_QSTR_state), MP_ROM_PTR(&card_state_obj)}};
static MP_DEFINE_CONST_DICT(slot_globals, slot_globals_table);
const mp_obj_module_t slot_module = {.base = {&mp_type_module},
                                     .globals = (mp_obj_dict_t *)&slot_globals};
MP_REGISTER_MODULE(MP_QSTR_card_slot, slot_module);

static bool dirty, ready, streaming;
static unsigned frames;
static unsigned char heap[8 * 1024 * 1024];
extern int bm_nativeui_init(unsigned);
extern int __real_bm_nativeui_render(const char *, const char *);

EM_JS(void, send_frame, (const unsigned char *pixels), {
    const buffer = HEAPU8.slice(pixels, pixels + 153600);
    postMessage({lcd : buffer}, [buffer.buffer]);
});
EM_JS(void, send_screen, (const char *name), { postMessage({screen : UTF8ToString(name)}); });
EM_JS(int, keys, (), { return Module['buttons'](); });
EM_JS(void, capture, (unsigned char *pixels), { Module['capture'](HEAPU8, pixels); });

static void yield_ms(unsigned delay) {
    if (dirty) {
        send_frame(sim_lcd);
        dirty = false;
    }
    emscripten_sleep(delay);
}
int bm_ui_init(void) {
    if (ready)
        return 0;
    ready = bm_nativeui_init(320) == 0;
    return ready ? 0 : -1;
}
int __wrap_bm_nativeui_render(const char *name, const char *config) {
    int result = __real_bm_nativeui_render(name, config);
    if (!result)
        send_screen(name);
    return result;
}
int bm_ui_flush(unsigned x, unsigned y, unsigned w, unsigned h, const uint8_t *data, unsigned len,
                int defer) {
    if (x >= 320 || y >= 240 || w > 320 - x || h > 240 - y || len != w * h * 2)
        return -1;
    for (unsigned i = 0; i < h; ++i)
        memcpy(sim_lcd + ((y + i) * 320 + x) * 2, data + i * w * 2, w * 2);
    dirty = true;
    return 0;
}
// The full Pico composes the current camera image and progress together when
// a snapshot is available (op 11). The worker is always ready: bm_ui_flush
// already copied the pixels and yield_ms posts them before the next capture.
// Reporting unavailable would select the slow SPI fallback, which holds the
// previous image for as long as multipart decoding is making progress.
int bm_ui_dma(unsigned op) { return op == 11; }
unsigned bm_ui_heap_used(void) { return 0; }
void bm_ui_fatal(void) { abort(); }
int bm_display(unsigned op, unsigned x, unsigned y, unsigned w, unsigned h, const uint8_t *data,
               size_t len) {
    if (op == 3)
        return keys();
    if (op == 2)
        return bm_ui_flush(x, y, w, h, data, len, 0);
    return -1;
}
int bm_camera_init(void) { return 0; }
int bm_camera_capture(void) {
    yield_ms(32);
    capture(sim_camera);
    ++frames;
    return 0;
}
int bm_camera_preview(unsigned op) {
    switch (op) {
    case 0:
        streaming = true;
        frames = 0;
        send_screen("camera");
        return 0;
    case 1:
        return streaming ? bm_camera_capture() : -1;
    case 2:
        streaming = false;
        return 0;
    case 3:
        return streaming;
    case 4:
        return frames;
    case 5:
        return 0;
    default:
        return -1;
    }
}
int bm_camera_setting(int a, int b) { return 0; }
int bm_camera_timing(unsigned op) { return -1; }
uint32_t bm_ticks_ms(void) { return (uint32_t)emscripten_get_now(); }
mp_uint_t mp_hal_ticks_ms(void) { return bm_ticks_ms(); }
mp_uint_t mp_hal_ticks_us(void) { return (uint64_t)(emscripten_get_now() * 1000); }
void mp_hal_delay_ms(mp_uint_t ms) { yield_ms(ms); }
void mp_hal_delay_us(mp_uint_t us) { yield_ms(us / 1000); }
void mp_hal_set_interrupt_char(int c) {}
void bm_micropython_poll(void) {}
void bm_runtime_fault(void) { abort(); }
void bm_uart_write(const void *data, size_t len) {}
mp_uint_t mp_hal_stdout_tx_strn(const char *s, size_t len) {
    // Never relay application output or exception text to the browser console.
    return len;
}
mp_lexer_t *mp_lexer_new_from_file(qstr filename) { mp_raise_OSError(MP_ENOENT); }
void nlr_jump_fail(void *value) { abort(); }
void __fatal_error(const char *message) { abort(); }
static mp_obj_t port_open(size_t n, const mp_obj_t *args, mp_map_t *kwargs) {
    mp_raise_OSError(MP_ENODEV);
}
MP_DEFINE_CONST_FUN_OBJ_KW(mp_builtin_open_obj, 1, port_open);
mp_import_stat_t mp_import_stat(const char *path) { return MP_IMPORT_STAT_NO_EXIST; }

// Preserve both the C stack and Wasm locals across collections, as in the
// upstream MicroPython webassembly port.
static void roots(void *start, void *end) { gc_collect_root(start, (void **)end - (void **)start); }
void gc_collect(void) {
    gc_collect_start();
    emscripten_scan_stack(roots);
    emscripten_scan_registers(roots);
    gc_collect_end();
}
EM_JS(void, stopped, (), { postMessage({stopped : true}); });
int main(void) {
    mp_cstack_init_with_sp_here(768 * 1024);
    gc_init(heap, heap + sizeof(heap));
    mp_init();
    nlr_buf_t nlr;
    if (nlr_push(&nlr) == 0) {
        mp_import_name(MP_QSTR_browser_cards, mp_const_none, MP_OBJ_NEW_SMALL_INT(0));
        mp_import_name(MP_QSTR_seedsigner_boot, mp_const_none, MP_OBJ_NEW_SMALL_INT(0));
        nlr_pop();
    }
    stopped();
    return 0;
}
