/* SPDX-License-Identifier: GPL-2.0-or-later
 * No PTP, device or file access. Exercise the camera include directly. */
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define BMPPITCH 960
#define BMP_HDMI_OFFSET (30*BMPPITCH+120)
#define BMP_VRAM_SIZE (540*BMPPITCH)
enum {width=720, height=480, total=width*height, maximum=16384};
static _Alignas(4096) unsigned char storage[2][0x80000];
static unsigned char *front;
static unsigned char packet[maximum+2], flat[total];
static uint32_t LCD_Palette[3*256];
static int display=1, *state=&display;
#define DISPLAY_STATEOBJ state
#define DISPLAY_IS_ON (*state)
static int EXT_MONITOR_CONNECTED,ml_shutdown_requested,lv,LV_PAUSED;
static volatile unsigned studio_rt_epoch,studio_rt_flips;
static unsigned action,copies,reads;

static unsigned char *crop(int page)
{
    return storage[page]+8+BMP_HDMI_OFFSET;
}
static unsigned char *bmp_vram_raw(void)
{
    reads++;
    return front;
}
static void *copy_and_flip(void *dst,const void *src,size_t len)
{
    void *p=memcpy(dst,src,len);
    if (++copies==1) switch (action)
    {
        case 1: front=crop(1); break;
        case 2: studio_rt_flips+=2; break;
        case 3: studio_rt_epoch++; break;
        case 4: display=0; break;
        case 5: EXT_MONITOR_CONNECTED=1; break;
        case 6: ml_shutdown_requested=1; break;
    }
    return p;
}
#define memcpy copy_and_flip
#include "panel.inc"
#undef memcpy

static void reset(unsigned event)
{
    display=1;state=&display;
    EXT_MONITOR_CONNECTED=ml_shutdown_requested=lv=LV_PAUSED=0;
    front=crop(0);action=event;copies=reads=0;
}
static void check_slice(unsigned off,unsigned n)
{
    reset(0);
    packet[0]=packet[n+1]=0xa9;
    assert(sl_panel(packet+1,off,n));
    assert(!memcmp(packet+1,flat+off,n));
    assert(packet[0]==0xa9 && packet[n+1]==0xa9);
    assert(reads==2 && copies<=24);
}
static void slices(void)
{
    memset(storage,0xdd,sizeof(storage));
    for(unsigned i=0;i<total;i++){
        flat[i]=(i*241u)^(i>>8);
        crop(0)[(i/width)*BMPPITCH+i%width]=flat[i];
    }
    unsigned packets=0;
    for(unsigned off=0;off<total;off+=maximum){
        check_slice(off,total-off<maximum?total-off:maximum);
        packets++;
    }
    assert(packets==22);
    for(unsigned off=0;off<total;off++) check_slice(off,1);
    for(unsigned y=1;y<height;y++) check_slice(y*width-1,2);
    unsigned seed=42;
    for(unsigned i=0;i<10000;i++){
        seed=seed*1664525u+1013904223u;
        unsigned off=seed%total;
        seed=seed*1664525u+1013904223u;
        unsigned n=1+seed%maximum;
        check_slice(off,total-off<n?total-off:n);
    }
    reset(0);front=crop(1);assert(sl_panel(packet,total-1,1) && packet[0]==0xdd);
    puts("PASS 22 packets, 345600 pixels individually, 479 row crossings, 10000 variable slices, both pages");
}
static void invalid(void)
{
    reset(0);
    assert(!sl_panel(NULL,0,1024));
    const unsigned invalid[][2]={
        {0,0},{total,0},{total,1},{total-1,2},{total-maximum+1,maximum},
        {0,maximum+1},{0,UINT_MAX},{1,UINT_MAX},{UINT_MAX-7,10},{UINT_MAX,1}
    };
    for(unsigned i=0;i<sizeof(invalid)/sizeof(*invalid);i++)
        assert(!sl_panel(packet,invalid[i][0],invalid[i][1]));
    assert(!copies && !reads);
    unsigned char *p[]={NULL,storage[0]+8,crop(0)+8,crop(0)+0x3c0,
        (unsigned char *)(uintptr_t)0x100,(unsigned char *)(~(uintptr_t)0-0xeff)};
    for(unsigned i=0;i<sizeof(p)/sizeof(*p);i++){
        front=p[i];
        assert(!sl_panel(packet,0,maximum) && !copies);
    }
    for(unsigned i=0;i<6;i++){
        reset(0);
        switch(i){
            case 0: state=NULL;break;
            case 1: display=0;break;
            case 2: EXT_MONITOR_CONNECTED=1;break;
            case 3: ml_shutdown_requested=1;break;
            case 4: lv=1;break;
            case 5: LV_PAUSED=1;break;
        }
        assert(!sl_panel(packet,0,maximum));
        assert(!copies && !reads);
        assert(sl_panel_palette(packet,0,1024)==!ml_shutdown_requested && !reads);
    }
    for(unsigned i=1;i<=6;i++){
        reset(i);assert(!sl_panel(packet,719,maximum));
        if(i==2 || i==3 || i==6){reset(i);assert(!sl_panel_palette(packet,0,1024));}
    }
    puts("PASS bad bounds, wraparound, non-LCD layouts, disabled states, transitions and A-B-A");
}
static void palette(void)
{
    reset(0);
    for(unsigned i=0;i<256;i++){
        LCD_Palette[3*i]=0xaaaaaaaa;
        LCD_Palette[3*i+1]=0xbbbbbbbb;
        LCD_Palette[3*i+2]=0x0380ff00u+i;
    }
    assert(!sl_panel_palette(NULL,0,1024) && !sl_panel_palette(packet,1,1024));
    assert(!sl_panel_palette(packet,0,1023) && !sl_panel_palette(packet,0,1025));
    assert(!sl_panel_palette(packet,UINT_MAX,1024) && !sl_panel_palette(packet,0,UINT_MAX));
    assert(!copies && !reads);
    packet[0]=packet[1025]=0x31;
    assert(sl_panel_palette(packet+1,0,1024));
    assert(packet[0]==0x31 && packet[1025]==0x31);
    for(unsigned i=0;i<256;i++){
        const unsigned char *p=packet+1+i*4;
        assert(p[0]==i && p[1]==255 && p[2]==128 && p[3]==3);
    }
    puts("PASS palette: only 256 color values, little-endian, unaligned destination, fixed length");
}
int main(void)
{
    slices();invalid();palette();
    return 0;
}
