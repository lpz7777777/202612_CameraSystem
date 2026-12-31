/* SPDX-License-Identifier: GPL-2.0-or-later
 * Studio S17. File reads, display ownership and user exit are distinct.
 * A Canon redraw can momentarily clear all three LCD/PLAY/front flags. */
int studio_view_pending(void) {return lab_viewing;}
static int pv_host(void)
{
    if (!DISPLAY_STATEOBJ || !DISPLAY_IS_ON || !pview_allowed()) return 0;
    if (((uintptr_t)bmp_vram_raw()&0xfff)!=0x100) return 0;
    return pv_idle ? studio_shoot_dialog() : PLAY_MODE;
}
static int pv_live(void)
{
    return !pview_leave && pv_owned && pv_host() && canon_gui_front_buffer_disabled();
}
int studio_view_owns_redraw(void)
{
    return lab_viewing && pv_live();
}

/* No drawing in the GUI callback. The physical PLAY first runs through
 * the normal 700D handlers. Observe it here on the film_play task. If it
 * has settled back at ShootOlcApp use only the bounded bitmap layer.
 * Never open a menu, re-enter PLAY in a loop, or take an unknown dialog. */
static int pv_acquire(int initial)
{
    unsigned native=0,idle=0;
    for (int i=0;i<(initial?110:48);i++)
    {
        if (pview_leave || !pview_allowed()) return 0;
        if (DISPLAY_STATEOBJ && DISPLAY_IS_ON && ((uintptr_t)bmp_vram_raw()&0xfff)==0x100)
        {
            native=PLAY_MODE ? native+1 : 0;
            idle=(!native && studio_shoot_dialog()) ? idle+1 : 0;
            if (native>=(initial?10:3) || idle>=(initial?30:16))
            {
                pv_idle=idle!=0;
                BMP_LOCK(
                    if (!pview_leave && pv_host())
                    {
                        canon_gui_disable_front_buffer();
                        pv_owned=1;
                    }
                )
                if (pv_live()) return 1;
            }
        }
        else native=idle=0;
        msleep(20);
    }
    return 0;
}

static int pv_screen(struct pv_frame *frame,unsigned char **colors)
{
    if (!*colors)
    {
        *colors=pv_mem(4096+1024,0);
        if (!*colors) return 0;
        lab_jpeg.palette(*colors,LCD_Palette);
    }
    int ok=0;
    BMP_LOCK(
        uint8_t *dst=bmp_vram();
        if (dst && pv_live())
        {
            unsigned y;
            for (y=0;y<LCDH;y++)
            {
                if ((y&15)==0 && (!pv_live() || bmp_vram()!=dst)) break;
                lab_jpeg.bitmap(dst+BMPPITCH*y,pv_at(frame,y),*colors,y);
            }
            ok=y==LCDH && pv_live() && bmp_vram()==dst;
        }
    )
    return ok;
}

/* Detect a new BMP page even if Canon restored the front flag before the
 * next input wake. Only sample our own title and a few points per row. */
static unsigned pv_stamp(void)
{
    unsigned stamp=0;
    BMP_LOCK(
        if (pv_live())
        {
            volatile unsigned char *p=bmp_vram();
            if (p)
            {
                stamp=(uintptr_t)p;
                for (unsigned y=9;y<480;y+=57)
                    for (unsigned x=22;x<720;x+=83)
                        stamp=stamp*33u+p[y*BMPPITCH+x];
            }
        }
    )
    return stamp;
}

static void pv_record(unsigned reason,unsigned addr,unsigned largest,unsigned elapsed,
                      unsigned repairs,unsigned stage)
{
    if (!pview_allowed() || lab_shooting || lab_running || get_shooting_card()!=get_ml_card()) return;
    const char *name="ML/FILM/VIEW.LOG";
    uint32_t n=0;
    int exists=!FIO_GetFileSize(name,&n);
    if (n>64000 || (!exists && lab_exists(name))) return;
    char line[416];
    snprintf(line,sizeof(line),"S17 V%02d bmp=%d max=%d page=%x hits=%d fallback=%d open=%d last=%d stage=%d exit=%d repair=%d idle=%d repeat=%d gui=%d/%d n=%d warm=%d used=%d tiles=%d detail=%d hd=%d ms=%d err=%d why=%d timeout=%d cancel=%d join=%d quality=%d\r\n",
        reason,pview_bmp,largest,addr,pview_hits,pview_fallbacks,elapsed,pview_ms,
        stage,pview_leave,repairs,pv_idle,pv_repeat,gui_state,CURRENT_GUI_MODE,pview_count,pv_loaded,pv_uses,pv_tiles,pv_detail,
        pv_ok,pv_cost,pv_bad,pv_last_error,pv_timeout,pv_cancelled,pv_joined,pv_quality);
    FILE *fp=exists?FIO_OpenFile(name,O_RDWR|O_SYNC):FIO_CreateFile(name);
    if (!fp) return;
    if (!n || FIO_SeekSkipFile(fp,0,SEEK_END)==n) FIO_WriteFile(fp,line,strlen(line));
    FIO_CloseFile(fp);
}


struct pv_session {
    struct pv_frame image,spare,base;
    uintptr_t page;
    uint32_t expected;
    unsigned char *colors;
    int holding,source,warm;
    unsigned first,repairs,largest,stage,total;
};
static int pv_snapshot(struct pv_session *v)
{
    if (!v->holding || !pv_live() || !pview_page(v->page) ||
        qr_digest(UNCACHEABLE(v->page))!=v->expected) return 0;
    volatile uint32_t *s=UNCACHEABLE(v->page);
    for (int y=0;y<LCDH;y++)
    {
        if (qr_page()!=v->page || !pv_live() || !PLAY_MODE) return 0;
        uint32_t *row=pv_at(&v->base,y);
        for (int x=0;x<LCDW/2;x++) row[x]=s[y*360+x];
    }
    return pview_page(v->page) && qr_digest(s)==v->expected;
}
static void pv_frame_copy(struct pv_frame *to,struct pv_frame *from)
{
    for (int i=0;i<PV_PARTS;i++) memcpy(to->part[i],from->part[i],PV_PART);
}
static void pv_restore(struct pv_session *v)
{
    if (v->holding && !pv_idle && pview_page(v->page) && canon_gui_front_buffer_disabled())
    {
        BMP_LOCK(bmp_fill(COLOR_BLACK,0,0,720,480);)
        if (!pview_swap(v->page,&v->image,v->expected)) pview_bmp=1;
    }
    v->holding=0;
}
static struct pv_frame *pv_dest(struct pv_session *v)
{
    if (v->holding && !pv_get(&v->spare,2) && !pv_get(&v->spare,1)) pv_restore(v);
    return v->holding ? &v->spare : &v->image;
}
static int pv_recover(struct pv_session *v)
{
    if (pv_live()) return 1;
    if (!pv_acquire(0)) return 0;
    v->repairs++;
    if (pv_idle || !pview_page(v->page)) pview_bmp=1;
    return 1;
}
static int pv_overlay(const struct pview_item *item,int pos)
{
    int ok=0;
    BMP_LOCK(
        uint8_t *page=bmp_vram_raw();
        unsigned epoch=studio_rt_epoch;
        unsigned flips=studio_rt_flips;
        if (pv_live() && page && bmp_vram())
        {
            pview_label(item,pos);
            ok=studio_rt_commit(ST_RT_VIEW,epoch,flips,page);
        }
    )
    return ok;
}
static int pv_present(struct pv_session *v,const struct pview_item *it,int pos,struct pv_frame *dst)
{
    if (!pv_recover(v)) return 0;
    /* Canon can finish its own playback after our initial check. Adopt
     * only a currently valid LCD page, and only before the first swap.
     * Never replace a live page's restore buffer with another page. */
    if (!v->holding && !pv_idle && !pview_page(v->page))
    {
        uintptr_t latest=qr_page();
        if (pview_page(latest) && pv_live()) {v->page=latest;pview_bmp=0;}
    }
    if (pv_idle || !pview_page(v->page)) pview_bmp=1;
    int swapped=!pview_bmp;
    if (swapped)
    {
        if (!v->holding) v->expected=qr_digest(UNCACHEABLE(v->page));
        if (!pview_swap(v->page,dst,v->expected))
        {
            pview_bmp=1;
            return -1; /* discard a possibly partial swap */
        }
        v->holding=1;
        v->expected=qr_digest(UNCACHEABLE(v->page));
    }
    for (int retry=0;retry<4 && pv_reading();retry++)
    {
        if (!pv_recover(v)) break;
        if (pview_bmp)
        {
            if (swapped) return -1;
            if (!pv_screen(dst,&v->colors)) continue;
        }
        else if (!pview_page(v->page)) {pview_bmp=1;return -1;}
        if (pv_overlay(it,pos) && pv_live()) return 1;
        msleep(20);
    }
    return 0;
}
/* S17 lifecycle follows below. */
/* Only film_play can call pv_progress. The foreground pointers remain
 * live on its stack until pv_warm returns. Service INFO between decoded
 * stripes without losing an in-flight full-resolution read. */
static int pv_refresh(struct pv_session *,const struct pview_item *,int);
struct pv_front {
    struct pv_session *v;
    const struct pview_item *item;
    int pos;
    unsigned *stamp;
};
static struct pv_front *pv_front;
static void pv_service_ui(void)
{
    struct pv_front *f=pv_front;
    if (!f || pv_ui==pv_info || !pv_live() || pv_request!=pv_ticket) return;
    pv_ui=pv_info;
    if (pv_ui==1) pv_exif(pv_exposure,f->item);
    if (pv_request==pv_ticket && pv_refresh(f->v,f->item,f->pos)) *f->stamp=pv_stamp();
}
/* Read progress belongs on the BMP overlay. Never write a partial row
 * into the native picture while the decoder is still running. */
static void pv_progress(const struct pview_item *it,int z,unsigned percent)
{
    if (pv_background && pv_ticket==pv_request) {pv_service_ui();return;}
    if (!pv_reading() || !pv_live()) return;
    static unsigned last;
    unsigned now=get_ms_clock();
    if (percent && now-last<120) return;
    last=now;
    BMP_LOCK(
        if (pv_live() && pv_wanted() && bmp_vram())
        {
            if (!pview_bmp && !pv_presented && !percent) bmp_fill(COLOR_EMPTY,0,0,720,480);
            int ink=FONT(FONT_MED,COLOR_YELLOW,COLOR_BLACK);
            bmp_fill(COLOR_BLACK,0,0,720,26);
            bmp_printf(ink,10,0,"%s",rbf_translate("Reading photo"));
            bmp_printf(FONT(FONT_MED,COLOR_WHITE,COLOR_BLACK),193,0,"%s",it->path+17);
            if (z) bmp_printf(ink,423,0,"%s",z==3?"1:1":z==2?"4x":"2x");
            bmp_printf(ink,620,0,"%3d%%",percent);
            if (percent) bmp_fill(COLOR_YELLOW,0,24,720*percent/100,2);
        }
    )
}
static void pv_warm(struct pv_session *v,int pos)
{
    if (pview_count<2 || !studio_rt_can(ST_RT_PRELOAD) || !pv_reading()) return;
    int next=(pos+pview_count+pv_dir)%pview_count;
    if (v->warm==next) return;
    v->warm=-1;
    pv_target=next;
    pv_background=1;
    if (pv_get(&v->spare,2))
    {
        struct pview_item it=pv_item(next,v->total,1);
        if (pv_reading() && pv_scaled(&it,&v->spare,0,0,0) && pv_reading())
        {
            v->warm=next;
            if (pv_request!=pv_ticket) ++pv_joined;
            ++pv_loaded;
        }
    }
    pv_background=0;
}
static int pv_refresh(struct pv_session *v,const struct pview_item *it,int pos)
{
    if (pview_bmp && !pv_screen(v->holding?&v->spare:&v->image,&v->colors)) return 0;
    return pv_overlay(it,pos);
}
static void pview_show(void)
{
    struct pv_session v={.source=-1,.warm=-1,.stage=1};
    int n=0,failed=0,last=-1,lastz=0,repaint=0;
    pview_bmp=0;
    pview_ms=0;
    if (!pview_allowed() || pview_leave || lab_running) goto close;
    v.total=pview_total;
    studio_trim_graphics();
    n=pv_index();
    if (!n)
    {
        studio_rt_free(pv_book);pv_book=0;
        n=MIN(v.total,PVIEW_MAX);
    }
    if (!n || !pv_reading()) goto close;
    if (!lab_codec()) {failed=1;goto close;}
    v.stage=2;
    if (!pv_acquire(1)) {failed=2;goto close;}
    v.stage=3;
    v.largest=studio_lab_max_region();
    if (!pv_get(&v.image,0)) {failed=3;goto close;}
    v.page=pv_idle ? 0 : qr_page();
    pview_bmp=pv_idle || !pview_page(v.page);
    pview_count=n;
    while (!pview_leave && pview_allowed())
    {
        if (!pv_recover(&v)) {failed=6;break;}
        unsigned start=get_ms_clock();
        unsigned flags=cli();
        pv_request=pv_ticket;
        int pos=pview_pos,z=pv_zoom;
        pv_level=z;pv_x=pv_dx;pv_y=pv_dy;pv_ui=pv_info;
        sei(flags);
        if (v.total!=pview_total) {failed=7;break;}
        struct pview_item item=pv_item(pos,v.total,1);
        int same=!repaint && z<0 && lastz<0 && last>=0 && pos/9==last/9;
        if (repaint) last=-1;
        repaint=0;
        if (!pv_reading()) continue;
        /* A saved 720x480 overview is only ever a SET shortcut, never
         * used as pixel input to a magnified view. */
        if (z<=0 && v.base.part[0])
        {
            if (!z && pos==v.source)
            {
                struct pv_frame old=v.spare;
                v.spare=v.base;v.base=old;
                v.warm=pos;
            }
            pv_free(&v.base);v.source=-1;
        }
        if (same && !pview_bmp && (!pview_page(v.page) ||
            qr_digest(UNCACHEABLE(v.page))!=v.expected)) same=0;
        if (same)
        {
            if (!pv_overlay(&item,pos)) {repaint=1;continue;}
        }
        else
        {
            v.stage=4;
            if (z>0 && v.source!=pos && pos==last && !lastz && pv_quality==2)
            {
                v.warm=-1;
                if (!v.holding && !v.base.part[0] && v.spare.part[0])
                {
                    v.base=v.spare;
                    memset(&v.spare,0,sizeof(v.spare));
                }
                if (pv_get(&v.base,2))
                {
                    if (pview_bmp)
                    {
                        pv_frame_copy(&v.base,v.holding?&v.spare:&v.image);
                        v.source=pos;
                    }
                    else if (pv_snapshot(&v)) v.source=pos;
                }
            }
            struct pv_frame *dest=pv_dest(&v);
            int ok=0;
            int cached=!z && v.warm==pos && lab_sized(item.path,item.bytes);
            v.warm=-1;
            pv_quality=0;
            if (z<0)
                ok=pv_contact(pos,v.total,dest);
            else if (cached)
            {
                if (!v.holding)
                {
                    struct pv_frame old=v.image;
                    v.image=v.spare;v.spare=old;dest=&v.image;
                }
                if (lastz<=0) ++pv_uses;
                ok=1;
            }
            else
            {
                if (!z && item.head && pview_fast(&item,dest,pos) && pv_reading())
                {
                    pv_expand(dest);
                    pv_kind=1;
                    int quick=pv_present(&v,&item,pos,dest);
                    if (quick<0 || !pv_reading()) {last=-1;repaint=1;continue;}
                    if (!quick) {failed=5;break;}
                    ++pview_hits;
                    pv_presented=1;
                    pv_quality=1;
                    pview_ms=(unsigned)get_ms_clock()-start;
                    if (!v.first) v.first=(unsigned)get_ms_clock()-pv_started;
                    dest=pv_dest(&v);
                }
                if (!pv_reading()) {last=-1;continue;}
                pv_progress(&item,z,0);
                ok=pv_scaled(&item,dest,z,pv_x,pv_y);
            }
            if (!pv_reading()) {last=-1;continue;}
            pv_ui=pv_info;
            if (pv_ui==1 && z>=0) pv_exif(pv_exposure,&item);
            if (!pv_reading()) {last=-1;continue;}
            pv_kind=!ok ? 4:z>0?3:0;
            if (!ok)
            {
                for (int i=0;i<PV_PARTS;i++) memset(dest->part[i],0,PV_PART);
            }
            v.stage=5;
            int shown=pv_present(&v,&item,pos,dest);
            if (shown<0 || !pv_reading()) {last=-1;repaint=1;continue;}
            if (!shown) {failed=5;break;}
            if (ok && z>=0)
            {
                if (z) ++pv_detail;
                ++pv_ok;pv_quality=2;
            }
        }
        last=pos;lastz=z;
        v.stage=6;
        pv_presented=1;
        pview_ms=(unsigned)get_ms_clock()-start;
        if (!v.first) v.first=(unsigned)get_ms_clock()-pv_started;
        pv_delivered=pv_request+1;
        unsigned stamp=pv_stamp();
        int settle=0,attempted=0;
        while (pv_reading())
        {
            lab_wait_event(LAB_VIEW,settle<5 ? 85:200);
            if (!pv_reading()) break;
            int was_bmp=pview_bmp;
            int lost=!pv_live();
            if (lost && !pv_recover(&v)) {failed=6;goto close;}
            int changed=!pview_bmp && (pv_idle || !pview_page(v.page) ||
                (settle<5 && qr_digest(UNCACHEABLE(v.page))!=v.expected));
            if (lost || changed || stamp!=pv_stamp())
            {
                if (!lost) ++v.repairs;
                if (was_bmp && pview_bmp && !changed && (!v.holding || v.spare.part[0]) &&
                    pv_refresh(&v,&item,pos)) {stamp=pv_stamp();continue;}
                if (!pview_bmp && !changed && pv_overlay(&item,pos)) {stamp=pv_stamp();continue;}
                pview_bmp=1;repaint=1;break;
            }
            if (pv_ui!=pv_info && z>=0)
            {
                pv_ui=pv_info;
                if (pv_ui==1) pv_exif(pv_exposure,&item);
                if (!pv_reading()) break;
                if (!pv_refresh(&v,&item,pos)) {repaint=1;break;}
                stamp=pv_stamp();
            }
            if (settle<5) ++settle;
            if (settle>=3 && !attempted && !z && pv_quality==2 && !(pview_bmp && v.holding))
            {
                attempted=1;
                struct pv_front active={&v,&item,pos,&stamp};
                pv_front=&active;
                pv_warm(&v,pos);
                pv_front=0;
            }
        }
    }
close:
    pv_restore(&v);
    int owned=pv_owned;
    pv_owned=0;
    if (owned && !menu_shown) canon_gui_enable_front_buffer(!lab_stopping());
    studio_rt_free(v.colors);
    pv_free(&v.base);pv_free(&v.spare);pv_free(&v.image);
    studio_rt_free(pv_book);pv_book=0;
    if (pview_leave==1 && !lab_stopping() && !lv && !lens_info.job_state &&
        (PLAY_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY))
    {
        SetGUIRequestMode(0);
        for (int i=0;i<40 && !lab_stopping() && (PLAY_MODE || CURRENT_GUI_MODE);i++) msleep(30);
    }
    if (!pview_leave && !failed && !v.first && n) failed=6;
    if ((pview_leave==2 || (failed && !pview_leave)) && pview_allowed() &&
        !CURRENT_GUI_MODE && gui_state==GUISTATE_IDLE)
    {
        SetGUIRequestMode(GUIMODE_PLAY);
        for (int i=0;i<30 && !PLAY_MODE && pview_allowed();i++) msleep(30);
    }
    if (failed && !pview_leave && pview_allowed())
        NotifyBox(1600,"%s V%02d",rbf_translate("Viewer failed"),failed);
    if (n || failed) pv_record(pview_leave?0:failed,v.page,v.largest,v.first,v.repairs,v.stage);
    lab_viewing=0;
}
static void pview_task(void *unused)
{
    lab_listen(LAB_VIEW,"film.view");
    for (;;)
    {
        if (!lab_viewing) lab_wait_event(LAB_VIEW,2000);
        if (lab_viewing) pview_show();
    }
}
TASK_CREATE("film_play",pview_task,0,0x1d,0x4000);
