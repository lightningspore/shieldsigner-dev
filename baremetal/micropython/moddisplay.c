// SPDX-License-Identifier: MIT
// Explicit bench240 hardware API; not a generic GPIO-output escape hatch.
#define PANEL_WIDTH (BM_FULL_PICO_LCD ? 320 : 240)
#include <string.h>
#include "py/runtime.h"
#include "py/mperrno.h"
extern int bm_display(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,const uint8_t *,size_t);
static void checked(int status){if(status<0)mp_raise_OSError(MP_EIO);}
static mp_obj_t display_init(size_t n,const mp_obj_t *args,mp_map_t *kwargs){
    static const mp_arg_t allowed[]={
        {MP_QSTR_profile,MP_ARG_REQUIRED|MP_ARG_OBJ,{.u_obj=MP_OBJ_NULL}},
        {MP_QSTR_software_spi,MP_ARG_KW_ONLY|MP_ARG_BOOL,{.u_bool=false}}};
    mp_arg_val_t v[2];mp_arg_parse_all(n,args,kwargs,2,allowed,v);
    const char *profile=mp_obj_str_get_str(v[0].u_obj);
    int base=!strcmp(profile,"bench240")?0:!strcmp(profile,"mini-pcb240")?2:!strcmp(profile,"full-pico320")?4:-1;
    if(base<0)mp_raise_ValueError(MP_ERROR_TEXT("explicit PCB display profile required"));
    checked(bm_display(0,base+v[1].u_bool,0,0,0,NULL,0));return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(display_init_obj,1,display_init);
static mp_obj_t display_fill(mp_obj_t color){
    mp_int_t value=mp_obj_get_int(color);if(value<0||value>65535)mp_raise_ValueError(MP_ERROR_TEXT("RGB565 color0..65535 required"));
    checked(bm_display(1,value,0,0,0,NULL,0));return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(display_fill_obj,display_fill);
static mp_obj_t display_blit(size_t n,const mp_obj_t *args){
    (void)n;mp_int_t v[4];for(size_t i=0;i<4;i++)v[i]=mp_obj_get_int(args[i]);
    if(v[0]<0||v[1]<0||v[2]<=0||v[3]<=0||v[0]>PANEL_WIDTH||v[1]>240||v[2]>PANEL_WIDTH||v[3]>240||v[0]+v[2]>PANEL_WIDTH||v[1]+v[3]>240)mp_raise_ValueError(MP_ERROR_TEXT("window outside panel"));
    mp_buffer_info_t data;mp_get_buffer_raise(args[4],&data,MP_BUFFER_READ);
    if(data.len!=(size_t)(v[2]*v[3]*2))mp_raise_ValueError(MP_ERROR_TEXT("RGB565 big-endian buffer length mismatch"));
    checked(bm_display(2,v[0],v[1],v[2],v[3],data.buf,data.len));return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(display_blit_obj,5,5,display_blit);
static mp_obj_t display_nv12(mp_obj_t frame){
    mp_buffer_info_t data;mp_get_buffer_raise(frame,&data,MP_BUFFER_READ);
    if(data.len!=640*480*3/2)mp_raise_ValueError(MP_ERROR_TEXT("640x480 NV12 frame required"));
    checked(bm_display(5,0,0,0,0,data.buf,data.len));return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(display_nv12_obj,display_nv12);
#if BM_FULL_PICO_LCD
// FLM1 indexed sprite track. Frame data is untrusted, never executable.
static mp_obj_t movie_frame(mp_obj_t clip, mp_obj_t number) {
    mp_buffer_info_t data;
    mp_get_buffer_raise(clip, &data, MP_BUFFER_READ);
    const uint8_t *p = data.buf;
    mp_int_t frame = mp_obj_get_int(number);
    if (data.len != 24000 || memcmp(p,"FLM1",4) || p[4]>64 ||
            frame<0 || frame>=p[5]) goto invalid;
    const uint8_t *sprite[64];
    size_t pos = 9680;
    for (int i=0; i<p[4]; i++) {
        if (pos+2>data.len) goto invalid;
        sprite[i]=p+pos;
        int w=p[pos], h=p[pos+1];
        if (!w || (w&1) || w>64 || !h || h>64) goto invalid;
        pos+=2+w*h/2;
    }
    for (int f=0; f<frame; f++) {
        if (pos>=data.len) goto invalid;
        pos+=1+3*p[pos];
    }
    if (pos>=data.len) goto invalid;
    int count=p[pos++];
    if (count>64 || pos+3*count>data.len) goto invalid;
    static uint8_t canvas[120][160];
    for (int y=0;y<120;y++) for (int x=0;x<160;x+=2) {
        uint8_t v=p[80+80*y+x/2];
        canvas[y][x]=v>>4;
        canvas[y][x+1]=v&15;
    }
    for (int i=0;i<count;i++,pos+=3) {
        if (p[pos]>=p[4]) goto invalid;
        const uint8_t *s=sprite[p[pos]];
        int x=p[pos+1]-64, y=p[pos+2]-64;
        for (int j=0;j<s[1];j++) for (int k=0;k<s[0];k++) {
            if ((unsigned)(x+k)>=160 || (unsigned)(y+j)>=120) continue;
            uint8_t v=s[2+(j*s[0]+k)/2];
            v=(k&1)?v&15:v>>4;
            if(v) canvas[y+j][x+k]=v;
        }
    }
    // Send only the changed spans. Merge adjacent 4x4 tiles to limit SPI
    // setup overhead. Force a repaint on the first frame of each clip.
    static uint8_t previous[120][160], band[8*640];
    for (int y=0;y<120;y+=4) {
        unsigned char dirty[40];
        for(int t=0;t<40;t++) {
            dirty[t]=(frame==0);
            for(int j=0;j<4;j++) {
                if (memcmp(&canvas[y+j][4*t],&previous[y+j][4*t],4)) dirty[t]=1;
            }
        }
        for(int t=0;t<40;) {
            if(!dirty[t]) {t++;continue;}
            int left=4*t;
            while(t<40 && (dirty[t] || (t<39 && dirty[t+1]))) t++;
            int width=4*t-left, stride=width*4;
            for(int j=0;j<4;j++) {
                for(int x=0;x<width;x++) {
                    const uint8_t *color=p+48+2*canvas[y+j][left+x];
                    uint8_t *dst=band+2*j*stride+4*x;
                    dst[0]=dst[2]=color[0];
                    dst[1]=dst[3]=color[1];
                }
                memcpy(band+(2*j+1)*stride,band+2*j*stride,stride);
            }
            checked(bm_display(2,2*left,2*y,2*width,8,band,8*stride));
        }
    }
    memcpy(previous,canvas,sizeof(canvas));
    return mp_const_none;
invalid:
    mp_raise_ValueError(MP_ERROR_TEXT("Invalid movie frame"));
}
static MP_DEFINE_CONST_FUN_OBJ_2(movie_frame_obj,movie_frame);
#endif
static mp_obj_t display_buttons(void){int value=bm_display(3,0,0,0,0,NULL,0);checked(value);return MP_OBJ_NEW_SMALL_INT(value);}
static MP_DEFINE_CONST_FUN_OBJ_0(display_buttons_obj,display_buttons);
static mp_obj_t display_status(void){
    static const qstr names[]={MP_QSTR_gpio_levels,MP_QSTR_gpio_ddr_low,MP_QSTR_gpio_ddr_high,MP_QSTR_mux_b,MP_QSTR_mux_c,MP_QSTR_mux_d,MP_QSTR_pull_b,MP_QSTR_pull_c,MP_QSTR_pull_d,MP_QSTR_spi_mux,MP_QSTR_spi_divisor,MP_QSTR_spi_cr0,MP_QSTR_spi_count,MP_QSTR_software_spi};
    mp_obj_t result=mp_obj_new_dict(0);
    for(size_t i=0;i<14;i++){int v=bm_display(4,i,0,0,0,NULL,0);checked(v);mp_obj_dict_store(result,MP_OBJ_NEW_QSTR(names[i]),mp_obj_new_int_from_uint(v));}
    return result;
}
static MP_DEFINE_CONST_FUN_OBJ_0(display_status_obj,display_status);
#if BM_FULL_PICO_LCD
static mp_obj_t display_spi_limit(mp_obj_t arg) {
    mp_int_t limit = mp_obj_get_int(arg);
    if (limit < 10000000 || limit > 15000000)
        mp_raise_ValueError(MP_ERROR_TEXT("SPI limit must be 10000000..15000000 Hz"));
    int hz = bm_display(6, limit, 0, 0, 0, NULL, 0);
    checked(hz);
    return mp_obj_new_int(hz);
}
static MP_DEFINE_CONST_FUN_OBJ_1(display_spi_limit_obj, display_spi_limit);
#endif
static const mp_rom_map_elem_t globals_table[]={
#if BM_FULL_PICO_LCD
    {MP_ROM_QSTR(MP_QSTR_spi_limit),MP_ROM_PTR(&display_spi_limit_obj)},
#endif
    {MP_ROM_QSTR(MP_QSTR___name__),MP_ROM_QSTR(MP_QSTR_display)},
    {MP_ROM_QSTR(MP_QSTR_init),MP_ROM_PTR(&display_init_obj)},
    {MP_ROM_QSTR(MP_QSTR_fill),MP_ROM_PTR(&display_fill_obj)},
    {MP_ROM_QSTR(MP_QSTR_blit),MP_ROM_PTR(&display_blit_obj)},
    {MP_ROM_QSTR(MP_QSTR_blit_nv12),MP_ROM_PTR(&display_nv12_obj)},
#if BM_FULL_PICO_LCD
    {MP_ROM_QSTR(MP_QSTR_movie_frame),MP_ROM_PTR(&movie_frame_obj)},
#endif
    {MP_ROM_QSTR(MP_QSTR_buttons),MP_ROM_PTR(&display_buttons_obj)},
    {MP_ROM_QSTR(MP_QSTR_status),MP_ROM_PTR(&display_status_obj)},
    {MP_ROM_QSTR(MP_QSTR_WIDTH),MP_ROM_INT(PANEL_WIDTH)},
    {MP_ROM_QSTR(MP_QSTR_HEIGHT),MP_ROM_INT(240)}};
static MP_DEFINE_CONST_DICT(globals,globals_table);
const mp_obj_module_t display_module={.base={&mp_type_module},.globals=(mp_obj_dict_t *)&globals};
MP_REGISTER_MODULE(MP_QSTR_display,display_module);
