// SPDX-License-Identifier: MIT
//! Native screen runtime; headless DUT0 never drives LCD or button pins.
use core::{ptr,sync::atomic::{AtomicBool,Ordering}};
const SHADOW:usize=0x02000000;
#[cfg(feature="bench-ui")]
const WIDTH:u32=super::display::WIDTH;
#[cfg(not(feature="bench-ui"))]
const WIDTH:u32=240;
const STRIDE:usize=WIDTH as usize*2;
pub const FRAME_BYTES:usize=STRIDE*240;
static CONSTRUCTED:AtomicBool=AtomicBool::new(false);
static READY:AtomicBool=AtomicBool::new(false);
extern "C" {fn bm_nativeui_init(width:u32)->i32;}
pub fn constructors(){
    if CONSTRUCTED.swap(true,Ordering::AcqRel){return;}
    unsafe {
        extern "C" {static __init_array_start:usize;static __init_array_end:usize;}
        let mut next=ptr::addr_of!(__init_array_start);
        let end=ptr::addr_of!(__init_array_end);
        while next<end {
            let address=next.read();
            let call:unsafe extern "C" fn()=core::mem::transmute(address);call();next=next.add(1);
        }
    }
}
#[no_mangle]
extern "C" fn bm_ui_init()->i32 {
    if READY.load(Ordering::Acquire){return 0;}
    if !unsafe{super::c_alloc::check()}{return -1;}
    #[cfg(feature="bench-ui")]
    if super::display::init(false).is_err(){return -1;}
    #[cfg(feature="full-pico-lcd")]
    if super::display::fill(0).is_err(){return -1;}
    unsafe {ptr::write_bytes(SHADOW as *mut u8,0,FRAME_BYTES);}
    let result=unsafe{bm_nativeui_init(WIDTH)};if result==0{READY.store(true,Ordering::Release);}result
}
#[no_mangle]
unsafe extern "C" fn bm_ui_flush(x:u32,y:u32,w:u32,h:u32,data:*const u8,length:usize,defer:i32)->i32 {
    if data.is_null()||w==0||h==0||x>=WIDTH||y>=240||w>WIDTH||h>240||x+w>WIDTH||y+h>240||length!=(w*h*2)as usize{return -1;}
    for row in 0..h as usize {
        ptr::copy_nonoverlapping(data.add(row*w as usize*2),(SHADOW as *mut u8).add(((y as usize+row)*WIDTH as usize+x as usize)*2),w as usize*2);
    }
    if defer!=0 { return 0; }
    #[cfg(feature="bench-ui")]
    if super::display::blit(x as u16,y as u16,w as u16,h as u16,core::slice::from_raw_parts(data,length)).is_err(){return -1;}
    super::usb::poll();0
}
#[no_mangle]
extern "C" fn bm_ui_heap_used()->u32{super::heap::used()as u32}
#[no_mangle]
extern "C" fn bm_ui_fatal()->!{super::reset_record::simple(4);super::put(b"@@FAIL native-ui-fatal\r\n");super::reset()}

// Synchronous ownership transfer into the C++ surface's own little-endian RGB565
// buffer. The borrowed NV12 view is never retained beyond this call.
#[no_mangle]
unsafe extern "C" fn bm_ui_scan_convert(frame:*const u8,length:usize,output:*mut u8,capacity:usize)->i32 {
    if frame.is_null()||output.is_null()||length!=super::rgb565::FRAME_BYTES||capacity!=FRAME_BYTES{return -1;}
    let source=core::slice::from_raw_parts(frame,length);
    let mut row=[0;STRIDE];
    for y in 0..240 {
        if super::rgb565::center_crop_row(source,y,&mut row).is_err(){return -1;}
        for x in 0..WIDTH as usize {
            output.add(y*STRIDE+x*2).write(row[x*2+1]);
            output.add(y*STRIDE+x*2+1).write(row[x*2]);
        }
    }
    0
}


#[no_mangle]
extern "C" fn bm_ui_dma(op:u32)->i32 {
    #[cfg(feature="full-pico-lcd")]
    match op {
        10 => {
            let data=unsafe { core::slice::from_raw_parts(SHADOW as *const u8, FRAME_BYTES) };
            super::display::preview_dma(data).map_or(-1,|_|0)
        }
        11 => super::lcd_dma::available() as i32,
        _ => super::lcd_dma::stat(op) as i32,
    }
    #[cfg(not(feature="full-pico-lcd"))]
    { let _=op; 0 }
}
