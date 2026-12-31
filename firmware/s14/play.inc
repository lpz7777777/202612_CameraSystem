/* SPDX-License-Identifier: GPL-2.0-or-later
 * Read-only viewer for JPEGs successfully published in this boot.
 * Canon may be displaying a different shot (or the paired RAW preview).
 * Its playback cursor is never used as a filename and its actions are
 * blocked until our image and bitmap have been released.
 */
struct pview_item {
    char path[32];
    unsigned bytes,checksum,id,preview,head,slot;
};
static struct pview_item pview_saved[PVIEW_MAX];
static volatile unsigned pview_hits,pview_fallbacks;
static volatile int pview_leave, pview_pos, pview_count;

static void lab_play_saved(const char *path,unsigned bytes,unsigned checksum,unsigned id,const struct lab_cache *cache)
{
    if (!path || !id || id>=COUNT(studio_film_stock) || !bytes ||
        strlen(path)!=29 || strncmp(path,"B:/DCIM/",8) || path[16]!='/' ||
        strcmp(path+25,".JPG")) return;
    struct pview_item item={.bytes=bytes,.checksum=checksum,.id=id};
    memcpy(item.path,path,30);
    if (cache->ready)
    {
        item.preview=cache->hash;item.head=cache->head;item.slot=cache->slot;
    }
    unsigned flags=cli();
    pview_saved[pview_total%PVIEW_MAX]=item;
    ++pview_total;
    sei(flags);
}

static int pview_allowed(void)
{
    return !lab_stopping() && !menu_shown && !studio_menu_opening &&
           !studio_popup_active() && !sensor_cleaning && !get_halfshutter_pressed() &&
           !lv && !LV_PAUSED && !RECORDING && !is_movie_mode() &&
           !EXT_MONITOR_CONNECTED && !lens_info.job_state && !is_intervalometer_running();
}

int studio_lab_play_event(struct event *event)
{
    int key=event->param;
    if (!lab_viewing)
    {
        /* Until the newest capture has been published, PLAY should show
         * Canon's current shot, not yesterday's last successful render. */
        if (key!=BGMT_PLAY || IS_FAKE(event) || !pview_total || !pview_allowed() ||
            lab_running || lab_busy() || lab_shooting || lab_head!=lab_tail || studio_lab_state>=4 ||
            (lab_full_at && (unsigned)(get_ms_clock()-lab_full_at)<3000) ||
            (lab_job_done && (unsigned)(get_ms_clock()-lab_done_ms)<200 && studio_lab_state!=3) ||
            !studio_shoot_dialog() || studio_film_busy || studio_menu_returning) return 1;
        pview_leave=pview_pos=pview_count=0;
        lab_viewing=1;
        return 0;
    }
    if (key==BGMT_PRESS_HALFSHUTTER)
    {
        pview_leave=1;
        return 1;
    }
    /* 700D button events only. Keep system messages and power controls
     * flowing. In particular never let TRASH, SET, Q or a touch gesture
     * act on the hidden Canon selection, even while loading or closing. */
    if (key==BGMT_TOUCH_1_FINGER || key==BGMT_UNTOUCH_1_FINGER ||
        key==BGMT_TOUCH_2_FINGER || key==BGMT_UNTOUCH_2_FINGER) return 0;
    if (key<0 || key>BGMT_UNPRESS_DOWN) return 1;
    if (pview_leave || IS_FAKE(event)) return 0;
    if (key==BGMT_MENU) pview_leave=1;
    if (key==BGMT_PLAY) pview_leave=2;
    if (pview_count>1)
    {
        if (key==BGMT_PRESS_LEFT || key==BGMT_WHEEL_LEFT || key==BGMT_WHEEL_UP)
            pview_pos=(pview_pos+1)%pview_count;
        if (key==BGMT_PRESS_RIGHT || key==BGMT_WHEEL_RIGHT || key==BGMT_WHEEL_DOWN)
            pview_pos=(pview_pos+pview_count-1)%pview_count;
    }
    return 0;
}

/* Only touch the known built-in LCD buffers, never a redirected LV or
 * external display. Recheck after potentially blocking codec and FIO calls. */
static int pview_page(uintptr_t page)
{
    if (!PLAY_MODE || !DISPLAY_STATEOBJ || !DISPLAY_IS_ON || EXT_MONITOR_CONNECTED ||
        lv || lens_info.job_state || lab_stopping() || qr_page()!=page ||
        (page!=YUV422_LV_BUFFER_1 && page!=YUV422_LV_BUFFER_2 &&
         page!=YUV422_LV_BUFFER_3)) return 0;
    struct vram_info *v=get_yuv422_vram();
    return v && v->vram==CACHEABLE(page) && v->width==720 && v->height==480 &&
           v->pitch==1440 && qr_page()==page;
}

struct pview_io {
    struct lab_io io;
    unsigned limit, started,pos;
    uintptr_t page;
};

static int pview_read(void *p,unsigned char *dst,unsigned max)
{
    struct pview_io *s=p;
    if (pview_leave || pview_pos!=(int)s->pos || !PLAY_MODE || qr_page()!=s->page ||
        get_halfshutter_pressed() || lens_info.job_state ||
        (unsigned)(get_ms_clock()-s->started)>15000u) return -1;
    int n=lab_read(&s->io,dst,max);
    if (n<=0 || (unsigned)n>s->limit-s->io.written) return -1;
    s->io.checksum=lab_sum(s->io.checksum,dst,n);
    s->io.written+=n;
    return n;
}

/* A hit reads 1 KiB of JPEG identity and 547 KiB of screen-ready data.
 * A missing, damaged or stale slot falls back to the verified DCIM decoder. */
static int pview_fast(const struct pview_item *item,uint32_t *image,uintptr_t page,int pos)
{
    if (!item->head || item->slot>=PVIEW_MAX || !lab_sized(item->path,item->bytes)) return 0;
    char name[40];
    pv_name(name,item->slot);
    if (!lab_sized(name,PV_LENGTH)) return 0;
    unsigned capacity=65536;
    unsigned char *dma=0;
    for (;capacity>=8192;capacity>>=1)
    {
        dma=__mem_malloc(capacity,MEM_DMA|MEM_LAB,__FILE__,__LINE__);
        if (dma) break;
    }
    if (!dma) return 0;
    int ok=0;
    FILE *fp=FIO_OpenFile(item->path,O_RDONLY|O_SYNC);
    if (!fp || FIO_ReadFile(fp,dma,1024)!=1024 || lab_sum(2166136261u,dma,1024)!=item->head) goto done;
    FIO_CloseFile(fp);
    fp=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (!fp) goto done;
    unsigned hash=2166136261u;
    for (unsigned k=0;k<PV_LENGTH;)
    {
        if (pview_leave || pview_pos!=pos || !pview_allowed() || !PLAY_MODE || qr_page()!=page) goto done;
        int n=MIN(capacity,PV_LENGTH-k);
        if (FIO_ReadFile(fp,dma,n)!=n) goto done;
        if (!k && (memcmp(dma,pv_magic,sizeof(pv_magic)) || dma[16]!=item->slot || dma[17]!=14 ||
                   dma[18]!=item->id || memcmp(dma+32,item->path,30))) goto done;
        int skip=k?0:PV_HEADER;
        unsigned char *dest=(unsigned char *)image+(k+skip-PV_HEADER);
        memcpy(dest,dma+skip,n-skip);
        hash=lab_sum(hash,dest,n-skip);
        k+=n;
    }
    ok=hash==item->preview;
done:
    if (fp) FIO_CloseFile(fp);
    free(dma);
    return ok;
}
static int pview_decode(const struct pview_item *item,uint32_t *image,uintptr_t page)
{
    struct pview_io r={.io={.token=lab_cancel,.checksum=2166136261u},
        .limit=item->bytes,.started=get_ms_clock(),.page=page};
    r.pos=pview_pos;
    if (pview_fast(item,image,page,r.pos)) {pview_hits++;return 1;}
    if (pview_leave || (int)r.pos!=pview_pos || !pview_allowed() || !pview_page(page)) return 0;
    ++pview_fallbacks;
    if (!lab_jpeg.preview_open || lab_abort(r.io.token) ||
        !lab_sized(item->path,item->bytes)) return 0;
    int valid=0;
    unsigned w=0,h=0,next=0;
    r.io.capacity=32768;
    r.io.dma=__mem_malloc(r.io.capacity,MEM_DMA|MEM_LAB,__FILE__,__LINE__);
    if (r.io.dma) r.io.push=r.io.dma; /* read-ahead only; decoder has no output callback */
    else r.io.dma=lab_dma();
    void *raw=lab_alloc(JS_PREVIEW_BYTES+8+3*PVIEW_W);
    if (!r.io.dma || !raw) goto done;
    uint8_t *arena=(uint8_t *)(((uintptr_t)raw+7)&~(uintptr_t)7);
    uint8_t *rgb=arena+JS_PREVIEW_BYTES;
    r.io.in=FIO_OpenFile(item->path,O_RDONLY|O_SYNC);
    if (!r.io.in || !lab_jpeg.preview_open(arena,JS_PREVIEW_BYTES,pview_read,&r,&w,&h) ||
        !w || !h || w>PVIEW_W || h>PVIEW_H) goto done;
    for (unsigned y=0;y<h;y++)
    {
        if (pview_leave || !pview_allowed() || !PLAY_MODE || qr_page()!=page ||
            !lab_jpeg.read(arena,rgb)) goto done;
        while (next<PVIEW_H && next*h<(y+1)*PVIEW_H)
        {
            pview_line(image+next*(PVIEW_W/2),rgb,w);
            ++next;
        }
    }
    valid=next==PVIEW_H && lab_jpeg.finish(arena) && r.io.written==item->bytes &&
          r.io.checksum==item->checksum && !lab_abort(r.io.token);
done:
    if (r.io.in) FIO_CloseFile(r.io.in);
    free(raw);
    free(r.io.dma);
    return valid;
}

/* Swap instead of keeping a second frame. While showing the film photo,
 * our private buffer contains the original native 648x432 centre region.
 * Never restore it over a different image, even on the same LCD page. */
static int pview_swap(uintptr_t page,uint32_t *image,uint32_t expected)
{
    volatile uint32_t *screen=UNCACHEABLE(page);
    if (!pview_page(page) || qr_digest(screen)!=expected || !pview_page(page)) return 0;
    for (unsigned y=0;y<PVIEW_H;y++)
    {
        if (!PLAY_MODE || qr_page()!=page || !DISPLAY_IS_ON || EXT_MONITOR_CONNECTED) return 0;
        volatile uint32_t *row=screen+(PVIEW_Y+y)*360+PVIEW_X/2;
        for (unsigned x=0;x<PVIEW_W/2;x++,image++)
        {
            uint32_t native=row[x];
            row[x]=*image;
            *image=native;
        }
    }
    return 1;
}

static void pview_label(const struct pview_item *item,int pos)
{
    bmp_fill(COLOR_EMPTY,PVIEW_X,PVIEW_Y,PVIEW_W,PVIEW_H);
    bmp_printf(FONT(FONT_MED,COLOR_YELLOW,COLOR_BLACK),12,0,"%s   %d/%d",
               rbf_translate("LUT JPEG"),pos+1,pview_count);
    bmp_printf(FONT_MED,220,0,"%s",studio_film_stock[item->id].name);
    bmp_printf(FONT_MED,533,0,"%s",item->path+17);
    bmp_printf(FONT_MED,12,456,"<   %s   >",item->path+8);
    bmp_printf(FONT_MED,375,456,"%s",rbf_translate("PLAY  Canon   MENU  Exit"));
}

static void pview_show(void)
{
    extern int studio_dashboard_event(int key);
    int host=0,owned=0,failed=0;
    uint32_t *image=NULL,*next_image=NULL;
    for (int i=0;i<75 && !pview_leave && !lab_play_ready();i++) msleep(20);
    if (pview_leave || !pview_allowed() || !studio_shoot_dialog()) goto close;
    if (!lab_play_ready()) {failed=1;goto close;}
    unsigned total=pview_total;
    pview_count=MIN(total,PVIEW_MAX);
    studio_dashboard_event(BGMT_PLAY);
    /* Ask Canon to establish its own PLAY page first. If no valid buffer
     * appears, leave native playback intact without clearing its bitmap. */
    SetGUIRequestMode(GUIMODE_PLAY);
    /* Use a valid and stable display page instead of an unconditional
     * 520 ms delay. Still bound the wait on cameras without a YUV page. */
    uintptr_t page=0;
    int stable=0;
    for (int i=0;i<105 && !pview_leave && pview_allowed();i++)
    {
        uintptr_t next=qr_page();
        if (next==page && pview_page(next))
        {
            if (++stable>=3) break;
        }
        else {page=next;stable=0;}
        msleep(20);
    }
    if (pview_leave || !pview_allowed()) goto close;
    if (stable<3 || !pview_page(page)) {failed=1;goto close;}
    /* Allocate only once Canon has switched modes. Release before exit. */
    image=lab_alloc(PVIEW_W*PVIEW_H*2);
    if (!image || !pview_page(page)) {failed=1;goto close;}
    if (!menu_request_image_backend()) {failed=1;goto close;}
    host=1;
    canon_gui_disable_front_buffer();
    owned=1;
    BMP_LOCK(bmp_fill(COLOR_BLACK,0,0,720,480);)
    int holding=0;
    uint32_t expected=0;
    while (!pview_leave && pview_allowed() && pview_page(page))
    {
        int pos=pview_pos;
        unsigned flags=cli();
        struct pview_item item=pview_saved[(total-1-pos)%PVIEW_MAX];
        sei(flags);
        if (total!=pview_total) break;
        /* Keep the old frame visible during navigation. image holds the
         * native center region until the very last swap on exit. */
        uint32_t *dest=holding?next_image:image;
        if (!pview_decode(&item,dest,page))
        {
            if (!pview_leave && pos!=pview_pos) continue;
            failed=!pview_leave;break;
        }
        if (pview_leave || !pview_allowed()) break;
        if (pos!=pview_pos) continue;
        if (!pview_page(page) || !canon_gui_front_buffer_disabled()) break;
        if (!holding) expected=qr_digest(UNCACHEABLE(page));
        if (!pview_swap(page,dest,expected)) {failed=1;break;}
        holding=1;
        expected=qr_digest(UNCACHEABLE(page));
        BMP_LOCK(
            if (PLAY_MODE && qr_page()==page)
            {
                bmp_fill(COLOR_BLACK,0,0,720,PVIEW_Y);
                bmp_fill(COLOR_BLACK,0,480-PVIEW_Y,720,PVIEW_Y);
                pview_label(&item,pos);
            }
        )
        while (!pview_leave && pos==pview_pos && pview_allowed() &&
               PLAY_MODE && DISPLAY_IS_ON && qr_page()==page && canon_gui_front_buffer_disabled())
            msleep(20);
        if (pview_leave || !pview_allowed() || !pview_page(page) ||
            !canon_gui_front_buffer_disabled()) break;
        if (!next_image) next_image=lab_alloc(PV_PIXELS);
        if (!next_image)
        {
            /* One-buffer mode on a full heap. Restore before reusing it. */
            BMP_LOCK(bmp_fill(COLOR_BLACK,0,0,720,480);)
            if (!pview_swap(page,image,expected)) {holding=0;break;}
            holding=0;
        }
    }
    if (holding && pview_page(page) && canon_gui_front_buffer_disabled())
    {
        BMP_LOCK(bmp_fill(COLOR_BLACK,0,0,720,480);)
        pview_swap(page,image,expected);
    }
close:
    free(next_image);
    free(image);
    if (owned && !menu_shown) canon_gui_enable_front_buffer(!lab_stopping());
    if ((host || pview_leave==1) && !lab_stopping() && !lv && !lens_info.job_state &&
        (PLAY_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY))
    {
        SetGUIRequestMode(0);
        for (int i=0;i<40 && !lab_stopping() && (PLAY_MODE || CURRENT_GUI_MODE);i++) msleep(30);
    }
    if ((pview_leave==2 || (failed && !pview_leave)) && pview_allowed() &&
        !CURRENT_GUI_MODE && gui_state==GUISTATE_IDLE)
    {
        SetGUIRequestMode(GUIMODE_PLAY);
        /* Keep destructive input blocked during the native page transition.
         * The regular Canon PLAY handler takes over as soon as it is visible. */
        for (int i=0;i<30 && !PLAY_MODE && pview_allowed();i++) msleep(30);
        if (PLAY_MODE && pview_allowed()) msleep(300);
    }
    if (failed && !pview_leave && pview_allowed())
        NotifyBox(1600,"%s",rbf_translate("Cannot open LUT JPEG"));
    lab_viewing=0;
}

static void pview_task(void *unused)
{
    for (;;)
    {
        msleep(40);
        if (lab_viewing) pview_show();
    }
}
TASK_CREATE("film_play",pview_task,0,0x1d,0x4000);
