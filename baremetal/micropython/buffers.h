// SPDX-License-Identifier: MIT
// Physical DMA addresses on the Pico, ordinary linear memory in the simulator.
#ifdef __EMSCRIPTEN__
extern unsigned char sim_camera[640 * 480 * 3 / 2];
extern unsigned char sim_lcd[320 * 240 * 2];
#define BM_CAMERA_BUFFER sim_camera
#define BM_LCD_BUFFER sim_lcd
#else
#define BM_CAMERA_BUFFER ((void *)0x03800000)
#define BM_LCD_BUFFER ((void *)0x02000000)
#endif
