/* SPDX-License-Identifier: GPL-2.0-or-later
 * EOS 700D.115 only. The ML live overlay task does the I/O, allocation
 * and colour transform. The existing display synchronization point only
 * latches known Canon sources and selects an already rendered output.
 * All LCD pointers use uncacheable aliases. No changes to the capture path. */
#include "studio_runtime.h"
#include "fio-ml.h"
#include "arm-mcr.h"
#include "studio_lv_row.h"
#include "studio_lv_hash.h"

enum { SLV_WIDTH=720, SLV_HEIGHT=480, SLV_PITCH=1440, SLV_SIZE=691200,
       SLV_TABLE=769, SLV_BYTES=7690 };
enum { SLV_OFF, SLV_WAIT, SLV_ACTIVE, SLV_NOMEM, SLV_BAD_FILE, SLV_BAD_PAGE, SLV_BUSY };
extern int studio_lv_stock(void);
extern int studio_lv_dialog(void);
extern int studio_film_lv_active(void);
extern int studio_film_powering_off(void);
extern void *studio_lv_take(void);
extern void studio_lv_release(void *p);
volatile unsigned studio_lv_frames, studio_lv_ms, studio_lv_status, studio_lv_fps10;
volatile int studio_lv_shown;
static void *slv_alloc;
static struct slv_map *slv_map;
static uint8_t *slv_bin;
static volatile uintptr_t slv_out,slv_original;
static volatile unsigned slv_ready;
static unsigned slv_prev,slv_expire,slv_retry,slv_sample,slv_count,slv_stride;
static unsigned slv_loaded,slv_fast;

static int slv_known(uintptr_t p)
{
    return UNCACHEABLE(p)==UNCACHEABLE(YUV422_LV_BUFFER_1) ||
           UNCACHEABLE(p)==UNCACHEABLE(YUV422_LV_BUFFER_2) ||
           UNCACHEABLE(p)==UNCACHEABLE(YUV422_LV_BUFFER_3);
}

/* Don't return a filtered source to histograms and metering overlays. */
uintptr_t studio_lv_original(void)
{
    uintptr_t native=slv_original;
    if (!native || !slv_out || YUV422_LV_BUFFER_DISPLAY_ADDR!=slv_out) return 0;
    return native;
}
static inline int slv_safe(void)
{
    return LV_NON_PAUSED && lv_dispsize==1 && !RECORDING && !is_movie_mode() &&
           !EXT_MONITOR_CONNECTED && DISPLAY_STATEOBJ && DISPLAY_IS_ON &&
           !sensor_cleaning && !lens_info.job_state && !get_halfshutter_pressed() &&
           !studio_film_powering_off() && studio_lv_dialog() &&
           vram_lv.width==SLV_WIDTH && vram_lv.height==SLV_HEIGHT && vram_lv.pitch==SLV_PITCH;
}

/* Caller has masked the short display handoff or is in the sync callback. */
static void slv_unlink(void)
{
    slv_ready=0;
    if (slv_out && YUV422_LV_BUFFER_DISPLAY_ADDR==slv_out && slv_known(slv_original))
        YUV422_LV_BUFFER_DISPLAY_ADDR=slv_original;
    studio_lv_shown=0;
}

static int slv_vsync(void)
{
    if (!slv_ready) return 0;
    uintptr_t p=YUV422_LV_BUFFER_DISPLAY_ADDR;
    if (!slv_safe() || !slv_out || display_filter_valid_image ||
        (p!=slv_out && !slv_known(p)))
    {
        slv_unlink();
        return 0;
    }
    if (p!=slv_out) slv_original=p;
    if (!slv_known(slv_original)) return 0;
    YUV422_LV_BUFFER_DISPLAY_ADDR=slv_out;
    studio_lv_shown=slv_ready;
    return 1;
}

static void slv_clear(void)
{
    unsigned flags=cli();
    slv_unlink();
    sei(flags);
}
static int slv_pause(unsigned reason,unsigned now)
{
    slv_clear();
    if (reason || !studio_lv_frames || LV_NON_PAUSED) studio_lv_status=reason;
    if (reason==SLV_OFF && LV_NON_PAUSED) studio_lv_fps10=0;
    slv_count=slv_prev=0;
    /* Retain output briefly for the display engine to finish reading and
     * for transient AF or WB changes. Never free the active LCD page. */
    if (slv_alloc && !slv_expire) slv_expire=now;
    /* Do not churn the shared screen and SD-backed tables during a short
     * comparison or dial burst. A shutter, exit or mode switch still uses
     * the normal retirement path, and the LCD always detaches first. */
    unsigned hold=(slv_alloc && reason==SLV_OFF && studio_film_lv_active() &&
                   studio_rt_can(ST_RT_LIVE) && !get_halfshutter_pressed())?1200u:240u;
    if (slv_alloc && (unsigned)(now-slv_expire)>hold)
    {
        unsigned flags=cli();
        int detach=YUV422_LV_BUFFER_DISPLAY_ADDR!=slv_out;
        if (detach) {slv_out=0; slv_original=0;}
        sei(flags);
        if (detach)
        {
            studio_lv_release(slv_alloc);
            slv_alloc=0;
            studio_rt_free(slv_map);
            studio_rt_free(slv_bin);
            slv_map=0;
            slv_bin=0;
            slv_loaded=0;
        }
    }
    return 0;
}

/* Check each byte against the shipped pack once. A missing or corrupted
 * pack leaves the ordinary Picture Style preview available. */
static int slv_load(void)
{
    if (slv_bin) return SLV_ACTIVE;
    const char *name="ML/FILM/LIVE.BIN";
    uint32_t size=0;
    if (FIO_GetFileSize(name,&size) || size!=SLV_BYTES) return SLV_BAD_FILE;
    void *raw=studio_rt_alloc(ST_RT_LIVE,SLV_BYTES,MEM_LAB_PIN|MEM_DMA);
    if (!raw) return SLV_NOMEM;
    FILE *fp=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    int ok=fp && FIO_ReadFile(fp,raw,SLV_BYTES)==SLV_BYTES;
    if (fp) FIO_CloseFile(fp);
    unsigned sum=2166136261u;
    if (ok) for (int i=0;i<SLV_BYTES;i++)
        sum=(sum^((uint8_t *)raw)[i])*16777619u;
    if (!ok || sum!=STUDIO_LV_HASH)
    {
        studio_rt_free(raw);
        return SLV_BAD_FILE;
    }
    slv_map=studio_rt_alloc(ST_RT_LIVE,sizeof(*slv_map),MEM_LAB_PIN);
    if (!slv_map) {studio_rt_free(raw);return SLV_NOMEM;}
    slv_bin=raw;
    return SLV_ACTIVE;
}

/* Return true for active colour so transparent menu browsing can tick
 * without enabling any other zebras or bypassing normal overlay guards. */
int studio_lv_step(int zoom)
{
    /* With no Studio page in flight, normal shooting returns before any
     * clock, interrupt masking, LCD memory access or filter preparation. */
    if (!slv_alloc && !studio_lv_dialog()) return 0;
    unsigned now=get_ms_clock();
    if (!slv_safe() || !studio_rt_can(ST_RT_LIVE))
        return slv_pause(SLV_OFF,now);
    int id=studio_lv_stock();
    if (id<1 || id>10) return slv_pause(SLV_OFF,now);
    if (zoom || defish_preview || anamorphic_preview || focus_peaking_as_display_filter() ||
        display_filter_buffer || display_filter_valid_image || module_display_filter_enabled())
        return slv_pause(SLV_BUSY,now);
    uintptr_t page=YUV422_LV_BUFFER_DISPLAY_ADDR;
    if (page && page==slv_out) page=slv_original;
    if (!slv_known(page)) return slv_pause(SLV_BAD_PAGE,now);
    if (slv_retry && now-slv_retry<1500u) return slv_pause(studio_lv_status,now);
    slv_retry=0;
    if (!slv_alloc)
    {
        /* Reserve the large region first; a small table must not fragment it. */
        slv_alloc=studio_lv_take();
        if (!slv_alloc) slv_alloc=studio_rt_alloc(ST_RT_LIVE,SLV_SIZE+63,MEM_LAB_PIN|MEM_DMA);
        if (!slv_alloc) { slv_retry=now;return slv_pause(SLV_NOMEM,now); }
        slv_out=((uintptr_t)slv_alloc+63u)&~63u;
        slv_stride=2;
    }
    int loaded=slv_load();
    if (loaded!=SLV_ACTIVE) {slv_retry=now;return slv_pause(loaded,now);}
    if (slv_loaded!=(unsigned)id)
    {
        slv_clear();
        slv_prepare(slv_map,slv_bin+(id-1)*SLV_TABLE);
        slv_loaded=id;
        /* First preview bypasses the previous stock's rate limiter. */
        slv_prev=slv_fast=0;
        slv_stride=2;
    }
    slv_expire=0;
    if (slv_prev && now-slv_prev<42u) return 1;
    if (!slv_safe() || !studio_rt_can(ST_RT_LIVE) || studio_lv_stock()!=id)
        return slv_pause(SLV_WAIT,now);
    /* ML's existing triple-buffer helper also accounts for the active
     * EDMAC writer and skipped letterbox lines. Never trust raw offsets,
     * other screens or the result of an earlier filter. */
    uint32_t *src=0,*ignored=0;
    display_filter_get_buffers(&src,&ignored);
    if (src && slv_known((uintptr_t)src)) page=(uintptr_t)src;
    src=UNCACHEABLE(page);
    uint32_t *dst=(uint32_t *)slv_out;
    if (src==dst) return slv_pause(SLV_BAD_PAGE,now);
    unsigned start=get_ms_clock();
    slv_prev=start;
    for (unsigned y=0;y<SLV_HEIGHT;y+=slv_stride)
    {
        if ((y&7)==0 && !slv_safe()) return slv_pause(SLV_WAIT,now);
        slv_line(src+360*y,dst+360*y,slv_map,slv_stride);
    }
    if (!slv_safe() || !studio_rt_can(ST_RT_LIVE) || studio_lv_stock()!=id)
        return slv_pause(SLV_WAIT,now);
    unsigned end=get_ms_clock();
    studio_lv_ms=end-start;
    /* Upgrade only after four consecutive fast frames. One expensive
     * frame reduces pixel work immediately. No extra framebuffer. */
    if (studio_lv_ms>48) {slv_stride=2;slv_fast=0;}
    else if (slv_stride==2 && studio_lv_ms<=19)
    {
        if (++slv_fast>=4) slv_stride=1;
    }
    else slv_fast=0;
    if (!slv_count) slv_sample=start;
    slv_count++;
    if (end-slv_sample>=1000u)
    {
        studio_lv_fps10=10000u*slv_count/(end-slv_sample);
        slv_count=0;
    }
    studio_lv_frames++;
    studio_lv_status=studio_lv_shown==id ? SLV_ACTIVE : SLV_WAIT;
    slv_ready=id;
    return 1;
}
