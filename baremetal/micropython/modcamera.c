// SPDX-License-Identifier: MIT
#include "buffers.h"
#include "py/runtime.h"
#include "py/mperrno.h"
extern int bm_camera_init(void);
extern int bm_camera_capture(void);
extern int bm_camera_setting(int,int);
extern int bm_camera_timing(unsigned int);
extern int bm_camera_preview(unsigned int);
#if BM_NATIVE_UI && BM_FULL_PICO_LCD
extern void bm_qr_preview_reset(void);
#else
static inline void bm_qr_preview_reset(void) {}
#endif
#if BM_FULL_PICO_LCD && !defined(__EMSCRIPTEN__)
extern int bm_camera_meter(unsigned);
static mp_obj_t camera_meter(void) {
    // Keep in sync with Feedback::meter_field. An empty histogram gives
    // None for the three percentiles, distinct from a black scene.
    static const qstr keys[] = {
        MP_QSTR_frame, MP_QSTR_sensor_period_us, MP_QSTR_exposure_us,
        MP_QSTR_exposure_lines, MP_QSTR_gain_code, MP_QSTR_ae_mean_q8,
        MP_QSTR_ae_p05, MP_QSTR_ae_p50, MP_QSTR_ae_p95,
        MP_QSTR_suggested_lines, MP_QSTR_suggested_gain_code,
        MP_QSTR_sensor_submissions, MP_QSTR_manual,
        MP_QSTR_raw_wait_us, MP_QSTR_isp_us, MP_QSTR_feedback_us, MP_QSTR_bayer_nr_iso,
        MP_QSTR_sensor_i2c_hz, MP_QSTR_frame_lines,
        MP_QSTR_awb_red_q8, MP_QSTR_awb_blue_q8,
        MP_QSTR_focus_v1, MP_QSTR_focus_v2, MP_QSTR_focus_h1, MP_QSTR_focus_h2,
    };
    if (bm_camera_meter(0) < 0) return mp_const_none;
    mp_obj_t result = mp_obj_new_dict(MP_ARRAY_SIZE(keys));
    for (unsigned i = 0; i < MP_ARRAY_SIZE(keys); ++i) {
        int value = bm_camera_meter(i);
        mp_obj_t item = value < 0 ? mp_const_none : mp_obj_new_int(value);
        if (keys[i] == MP_QSTR_manual) item = mp_obj_new_bool(value);
        mp_obj_dict_store(result, MP_OBJ_NEW_QSTR(keys[i]), item);
    }
    return result;
}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_meter_obj, camera_meter);
static mp_obj_t camera_adjust_scan_timing(void) {
    int status = bm_camera_preview(6);
    if (status < 0) mp_raise_OSError(MP_EIO);
    return mp_obj_new_bool(status);
}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_adjust_scan_timing_obj, camera_adjust_scan_timing);
extern int bm_camera_preview_start(unsigned, unsigned, unsigned, unsigned, unsigned, unsigned);
static mp_obj_t camera_start_preview(size_t n, const mp_obj_t *args, mp_map_t *kwargs) {
    // No keywords keeps the startup trace's bypass. Opt-in controls live
    // only for this preview session and never affect a subsequent capture.
    static const mp_arg_t allowed[] = {
        {MP_QSTR_brightness, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL}},
        {MP_QSTR_contrast, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL}},
        {MP_QSTR_saturation, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL}},
        {MP_QSTR_hue, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL}},
        {MP_QSTR_exposure_lines, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL}},
        {MP_QSTR_gain_code, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL}},
        {MP_QSTR_bayer_nr_iso, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL}},
        {MP_QSTR_focus_meter, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_obj = mp_const_false}},
    };
    mp_arg_val_t v[MP_ARRAY_SIZE(allowed)];
    mp_arg_parse_all(n, args, kwargs, MP_ARRAY_SIZE(allowed), allowed, v);
    unsigned color = 0, enable_color = 0;
    for (unsigned i = 0; i < 4; ++i) {
        mp_int_t channel = 128;
        if (v[i].u_obj != MP_OBJ_NULL) {
            channel = mp_obj_get_int(v[i].u_obj);
            enable_color = 1;
        }
        if (channel < 0 || channel > 255)
            mp_raise_ValueError(MP_ERROR_TEXT("preview color must be 0..255"));
        color |= (unsigned)channel << (8 * i);
    }
    mp_int_t lines = 0, gain = 128;
    if (v[4].u_obj != MP_OBJ_NULL) {
        lines = mp_obj_get_int(v[4].u_obj);
        if (lines < 1 || lines > 1352)
            mp_raise_ValueError(MP_ERROR_TEXT("exposure_lines must be 1..1352"));
    }
    if (v[5].u_obj != MP_OBJ_NULL) {
        gain = mp_obj_get_int(v[5].u_obj);
        if (!lines || gain < 128 || gain > 99614)
            mp_raise_ValueError(MP_ERROR_TEXT("gain_code needs exposure_lines and range 128..99614"));
    }
    mp_int_t iso = 0;
    if (v[6].u_obj != MP_OBJ_NULL) {
        iso = mp_obj_get_int(v[6].u_obj);
        if (iso < 50 || iso > 51200 || iso % 50 || ((iso / 50) & ((iso / 50) - 1)))
            mp_raise_ValueError(MP_ERROR_TEXT("bayer_nr_iso must be 50 times a power of two up to 51200"));
    }
    if (!mp_obj_is_bool(v[7].u_obj))
        mp_raise_ValueError(MP_ERROR_TEXT("focus_meter must be a bool"));
    int status = bm_camera_preview_start(color, enable_color, lines, gain, iso, v[7].u_obj == mp_const_true);
    if (status < 0) mp_raise_OSError(MP_EIO);
    bm_qr_preview_reset();
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(camera_start_preview_obj, 0, camera_start_preview);
#else
static mp_obj_t camera_start_preview(void){if(bm_camera_preview(0)<0)mp_raise_OSError(MP_EIO);bm_qr_preview_reset();return mp_const_none;}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_start_preview_obj,camera_start_preview);
#endif
static mp_obj_t camera_next_preview(void){int status=bm_camera_preview(1);if(status==-2)mp_raise_type(&mp_type_KeyboardInterrupt);if(status<0)mp_raise_OSError(MP_EIO);return mp_obj_new_memoryview('B',640*480*3/2,BM_CAMERA_BUFFER);}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_next_preview_obj,camera_next_preview);
static mp_obj_t camera_stop_preview(void){bm_camera_preview(2);bm_qr_preview_reset();return mp_const_none;}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_stop_preview_obj,camera_stop_preview);
static mp_obj_t camera_preview_status(void){mp_obj_t a[]={mp_obj_new_bool(bm_camera_preview(3)),mp_obj_new_int(bm_camera_preview(4))};return mp_obj_new_tuple(2,a);}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_preview_status_obj,camera_preview_status);
static mp_obj_t camera_init(void){if(bm_camera_init()<0)mp_raise_OSError(MP_EIO);return mp_const_none;}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_init_obj,camera_init);
static mp_obj_t camera_capture(void){if(bm_camera_capture()<0)mp_raise_OSError(MP_EIO);return mp_obj_new_memoryview('B',640*480*3/2,BM_CAMERA_BUFFER);}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_capture_obj,camera_capture);
static mp_obj_t camera_timings(void){
    mp_obj_t result=mp_obj_new_dict(0);
    int first=bm_camera_timing(0),complete=bm_camera_timing(1);
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_first_isp_us),first<0?mp_const_none:mp_obj_new_int(first));
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_capture_us),complete<0?mp_const_none:mp_obj_new_int(complete));
    return result;
}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_timings_obj,camera_timings);
static mp_obj_t camera_settings(size_t n,const mp_obj_t *args,mp_map_t *kwargs){
    static const mp_arg_t allowed[]={
        {MP_QSTR_ae_target,MP_ARG_KW_ONLY|MP_ARG_INT,{.u_int=-1}},
        {MP_QSTR_exposure_seed,MP_ARG_KW_ONLY|MP_ARG_INT,{.u_int=-1}},
#if BM_FULL_PICO_LCD && !defined(__EMSCRIPTEN__)
        {MP_QSTR_flicker_hz,MP_ARG_KW_ONLY|MP_ARG_OBJ,{.u_obj=MP_OBJ_NULL}},
#endif
    };
    mp_arg_val_t v[MP_ARRAY_SIZE(allowed)];
    mp_arg_parse_all(n,args,kwargs,MP_ARRAY_SIZE(allowed),allowed,v);
    if(v[0].u_int!=-1&&v[0].u_int!=0&&(v[0].u_int<8||v[0].u_int>200))mp_raise_ValueError(MP_ERROR_TEXT("ae_target must be0 or8..200"));
    if(v[1].u_int!=-1&&(v[1].u_int<1||v[1].u_int>1352))mp_raise_ValueError(MP_ERROR_TEXT("exposure_seed must be1..1352"));
#if BM_FULL_PICO_LCD && !defined(__EMSCRIPTEN__)
    if (v[2].u_obj != MP_OBJ_NULL) {
        mp_int_t hz = mp_obj_get_int(v[2].u_obj);
        if (hz != 0 && hz != 50 && hz != 60)
            mp_raise_ValueError(MP_ERROR_TEXT("flicker_hz must be 0, 50 or 60"));
        if (bm_camera_setting(5, hz) < 0)
            mp_raise_ValueError(MP_ERROR_TEXT("stop preview before changing flicker_hz"));
    }
#endif
    for(int i=0;i<2;i++)if(v[i].u_int!=-1&&bm_camera_setting(i,v[i].u_int)<0)mp_raise_ValueError(MP_ERROR_TEXT("invalid camera setting"));
    mp_obj_t result=mp_obj_new_dict(0);
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_width),mp_obj_new_int(640));
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_height),mp_obj_new_int(480));
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_format),mp_obj_new_str("NV12",4));
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_ae_target),mp_obj_new_int(bm_camera_setting(0,-1)));
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_exposure_seed),mp_obj_new_int(bm_camera_setting(1,-1)));
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_exposure_lines),mp_obj_new_int(bm_camera_setting(2,-1)));
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_gain_code),mp_obj_new_int(bm_camera_setting(3,-1)));
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_rust_heap_bytes),mp_obj_new_int(bm_camera_setting(4,-1)));
#if BM_FULL_PICO_LCD && !defined(__EMSCRIPTEN__)
    mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(MP_QSTR_flicker_hz),mp_obj_new_int(bm_camera_setting(5,-1)));
#endif
    return result;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(camera_settings_obj,0,camera_settings);
static const mp_rom_map_elem_t camera_globals_table[]={
#if BM_FULL_PICO_LCD && !defined(__EMSCRIPTEN__)
    {MP_ROM_QSTR(MP_QSTR_meter),MP_ROM_PTR(&camera_meter_obj)},
    {MP_ROM_QSTR(MP_QSTR_adjust_scan_timing),MP_ROM_PTR(&camera_adjust_scan_timing_obj)},
#endif
    {MP_ROM_QSTR(MP_QSTR___name__),MP_ROM_QSTR(MP_QSTR_camera)},
    {MP_ROM_QSTR(MP_QSTR_init),MP_ROM_PTR(&camera_init_obj)},
    {MP_ROM_QSTR(MP_QSTR_start_preview),MP_ROM_PTR(&camera_start_preview_obj)},
    {MP_ROM_QSTR(MP_QSTR_next_preview),MP_ROM_PTR(&camera_next_preview_obj)},
    {MP_ROM_QSTR(MP_QSTR_stop_preview),MP_ROM_PTR(&camera_stop_preview_obj)},
    {MP_ROM_QSTR(MP_QSTR_preview_status),MP_ROM_PTR(&camera_preview_status_obj)},
    {MP_ROM_QSTR(MP_QSTR_capture),MP_ROM_PTR(&camera_capture_obj)},
    {MP_ROM_QSTR(MP_QSTR_timings),MP_ROM_PTR(&camera_timings_obj)},
    {MP_ROM_QSTR(MP_QSTR_settings),MP_ROM_PTR(&camera_settings_obj)}};
static MP_DEFINE_CONST_DICT(camera_globals,camera_globals_table);
const mp_obj_module_t camera_module={.base={&mp_type_module},.globals=(mp_obj_dict_t *)&camera_globals};
MP_REGISTER_MODULE(MP_QSTR_camera,camera_module);
