// SPDX-License-Identifier: MIT
#include "buffers.h"
#include "py/runtime.h"
#include "py/mperrno.h"
extern int bm_qr_decode(const unsigned char *, unsigned, unsigned, unsigned char *,
    unsigned, unsigned, unsigned, unsigned);
extern int bm_camera_setting(int,int);
extern int bm_camera_preview(unsigned int);
#if BM_FULL_PICO_LCD && !defined(__EMSCRIPTEN__)
extern int bm_qr_stat(unsigned);
static mp_obj_t qr_scan_stats(void) {
    // Same order as bm_qr_stat. No image data, QR bytes or persistent log.
    static const qstr keys[] = {
        MP_QSTR_frame, MP_QSTR_path, MP_QSTR_readers, MP_QSTR_calls,
        MP_QSTR_format, MP_QSTR_inverted, MP_QSTR_reader_us, MP_QSTR_total_us,
        MP_QSTR_rejected, MP_QSTR_blue,
    };
    if (bm_qr_stat(0) < 0) return mp_const_none;
    mp_obj_t result = mp_obj_new_dict(MP_ARRAY_SIZE(keys));
    for (unsigned i = 0; i < MP_ARRAY_SIZE(keys); ++i)
        mp_obj_dict_store(result, MP_OBJ_NEW_QSTR(keys[i]), mp_obj_new_int(bm_qr_stat(i)));
    return result;
}
static MP_DEFINE_CONST_FUN_OBJ_0(qr_scan_stats_obj, qr_scan_stats);
#endif

static mp_obj_t read_luma(mp_obj_t pixels,mp_obj_t width_obj,mp_obj_t height_obj,bool preview){
    mp_int_t width=mp_obj_get_int(width_obj),height=mp_obj_get_int(height_obj);
    if(width<=0||width>640||height<=0||height>480)mp_raise_ValueError(MP_ERROR_TEXT("QR luma dimensions outside640x480"));
    mp_buffer_info_t image;mp_get_buffer_raise(pixels,&image,MP_BUFFER_READ);
    if(image.len!=(size_t)(width*height))mp_raise_ValueError(MP_ERROR_TEXT("packed luma buffer length mismatch"));
    unsigned char output[8192] = {0};
    unsigned frame = 0;
    int gain = 0;
#if BM_FULL_PICO_LCD
    if (preview && image.buf == BM_CAMERA_BUFFER && width == 640 && height == 480) {
        frame = bm_camera_preview(4);
        if (frame) gain = bm_camera_setting(3, -1);
    }
#else
    (void)preview;
#endif
    // Only a validated live camera plane has an associated NV12 allocation.
    // Other Python buffers are exactly width*height bytes.
    int count = bm_qr_decode(frame ? BM_CAMERA_BUFFER : image.buf, width, height,
        output, sizeof(output), frame, gain > 0 ? (unsigned)gain : 0,
        frame ? 640 * 480 * 3 / 2 : image.len);
    if (frame && count > 0) bm_camera_preview(5);
    if(count<0)mp_raise_OSError(MP_EIO);
    if(count==0)return mp_const_none;
    return mp_obj_new_bytes(output,count-1);
}
static mp_obj_t qr_decode(mp_obj_t p,mp_obj_t w,mp_obj_t h){return read_luma(p,w,h,false);}
static mp_obj_t qr_preview(mp_obj_t p,mp_obj_t w,mp_obj_t h){return read_luma(p,w,h,true);}
static MP_DEFINE_CONST_FUN_OBJ_3(qr_decode_obj,qr_decode);
static MP_DEFINE_CONST_FUN_OBJ_3(qr_preview_obj,qr_preview);
static const mp_rom_map_elem_t qr_globals_table[]={
    {MP_ROM_QSTR(MP_QSTR___name__),MP_ROM_QSTR(MP_QSTR_qr)},
#if BM_FULL_PICO_LCD && !defined(__EMSCRIPTEN__)
    {MP_ROM_QSTR(MP_QSTR_scan_stats),MP_ROM_PTR(&qr_scan_stats_obj)},
#endif
    {MP_ROM_QSTR(MP_QSTR_decode_preview),MP_ROM_PTR(&qr_preview_obj)},
    {MP_ROM_QSTR(MP_QSTR_decode),MP_ROM_PTR(&qr_decode_obj)}};
static MP_DEFINE_CONST_DICT(qr_globals,qr_globals_table);
const mp_obj_module_t qr_module={.base={&mp_type_module},.globals=(mp_obj_dict_t *)&qr_globals};
MP_REGISTER_MODULE(MP_QSTR_qr,qr_module);
