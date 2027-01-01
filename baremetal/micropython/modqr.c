// SPDX-License-Identifier: MIT
#include "buffers.h"
#include "../qr/preview_luma.h"
#include "py/runtime.h"
#include "py/mperrno.h"
extern int bm_qr_decode(const unsigned char *, unsigned, unsigned, unsigned char *,
    unsigned, unsigned, unsigned, PreviewHint *);
extern int bm_camera_setting(int,int);
extern int bm_camera_preview(unsigned int);
static unsigned previous, budget;
static bool searching;
static PreviewHint hint;

void bm_qr_preview_reset(void) {
    previous = budget = 0;
    searching = false;
    hint = (PreviewHint){0};
}

static mp_obj_t read_luma(mp_obj_t pixels,mp_obj_t width_obj,mp_obj_t height_obj,bool preview){
    mp_int_t width=mp_obj_get_int(width_obj),height=mp_obj_get_int(height_obj);
    if(width<=0||width>640||height<=0||height>480)mp_raise_ValueError(MP_ERROR_TEXT("QR luma dimensions outside640x480"));
    mp_buffer_info_t image;mp_get_buffer_raise(pixels,&image,MP_BUFFER_READ);
    if(image.len!=(size_t)(width*height))mp_raise_ValueError(MP_ERROR_TEXT("packed luma buffer length mismatch"));
    unsigned char output[8192];
    // A transition can splice two animated symbols. After a successful
    // read, give up to two successive fresh frames a fast-only attempt.
    // Always allow the full reader at startup, on gaps and every third miss.
    unsigned frame=0;
#if BM_FULL_PICO_LCD
    if(preview && image.buf==BM_CAMERA_BUFFER && width==640 && height==480)
        frame=bm_camera_preview(4);
#endif
    if (!frame || frame == 1 || frame != previous + 1) bm_qr_preview_reset();
    // Only the full Pico's live camera has a gain record for this frame.
    // The SC3336 gain code is Q7. Use spatial averaging at 16x and above.
    int gain = frame ? bm_camera_setting(3, -1) : 0;
    // In deep shade, repeated full-frame misses make the viewfinder
    // sluggish. Search every frame at reduced resolution and at least
    // every third frame at full resolution. Cancel on a gain recovery.
    bool very_dark = gain >= 64 * 128;
    if (searching && !very_dark) bm_qr_preview_reset();
    int count = bm_qr_decode(image.buf, width, height, output, sizeof(output),
        frame && budget, gain > 0 ? (unsigned)gain : 0, frame ? &hint : NULL);
    if (frame) {
        previous = frame;
        if (count > 0) {
            budget = 2;
            searching = false;
            bm_camera_preview(5);
        } else if (count < 0) {
            bm_qr_preview_reset();
        } else if (budget) {
            if (--budget == 0) bm_qr_preview_reset();
        } else if (very_dark) {
            budget = 2;
            searching = true;
        }
    }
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
    {MP_ROM_QSTR(MP_QSTR_decode_preview),MP_ROM_PTR(&qr_preview_obj)},
    {MP_ROM_QSTR(MP_QSTR_decode),MP_ROM_PTR(&qr_decode_obj)}};
static MP_DEFINE_CONST_DICT(qr_globals,qr_globals_table);
const mp_obj_module_t qr_module={.base={&mp_type_module},.globals=(mp_obj_dict_t *)&qr_globals};
MP_REGISTER_MODULE(MP_QSTR_qr,qr_module);
