/* SPDX-License-Identifier: GPL-2.0-or-later
 * Studio S16. File reads, display ownership and user exit are distinct.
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
            for (y=0;y<PVIEW_H;y++)
            {
                if ((y&15)==0 && (!pv_live() || bmp_vram()!=dst)) break;
                lab_jpeg.bitmap(dst+BMPPITCH*(y+PVIEW_Y)+PVIEW_X,pv_at(frame,y),*colors,y);
            }
            ok=y==PVIEW_H && pv_live() && bmp_vram()==dst;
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
    char line[320];
    snprintf(line,sizeof(line),"S16 V%02d bmp=%d max=%d page=%x hits=%d fallback=%d open=%d last=%d stage=%d exit=%d repair=%d idle=%d repeat=%d gui=%d/%d n=%d warm=%d used=%d tiles=%d detail=%d\r\n",
        reason,pview_bmp,largest,addr,pview_hits,pview_fallbacks,elapsed,pview_ms,
        stage,pview_leave,repairs,pv_idle,pv_repeat,gui_state,CURRENT_GUI_MODE,pview_count,pv_loaded,pv_uses,pv_tiles,pv_detail);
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
    int holding,source,warm,sharp;
    unsigned first,repairs,largest,stage,total;
};
static int pv_snapshot(struct pv_session *v)
{
    if (!v->holding || !pv_live() || !pview_page(v->page) ||
        qr_digest(UNCACHEABLE(v->page))!=v->expected) return 0;
    volatile uint32_t *s=UNCACHEABLE(v->page);
    for (int y=0;y<PVIEW_H;y++)
    {
        if (qr_page()!=v->page || !pv_live() || !PLAY_MODE) return 0;
        uint32_t *row=pv_at(&v->base,y);
        for (int x=0;x<PVIEW_W/2;x++) row[x]=s[(y+PVIEW_Y)*360+PVIEW_X/2+x];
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
    if (v->holding && !pv_get(&v->spare,1)) pv_restore(v);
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
/* Preload the nearest image in the current scroll direction. This runs
 * in film_play itself, with immediate generation cancellation on input.
 * The native restore copy is never available as a read-ahead buffer. */
static void pv_warm(struct pv_session *v,int pos)
{
    if (pview_count<2 || !studio_rt_can(ST_RT_PRELOAD)) return;
    int next=(pos+pview_count+pv_dir)%pview_count;
    if (v->warm==next) return;
    v->warm=-1;
    pv_background=1;
    if (pv_get(&v->spare,2))
    {
        struct pview_item it=pv_item(next,v->total,1);
        if (pv_reading() && pview_decode(&it,&v->spare) && pv_reading())
        {
            v->warm=next;
            ++pv_loaded;
        }
    }
    pv_background=0;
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
    /* Index live DCIM entries only. Never look through backups or
     * include deleted images merely because a PV cache remains. */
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
        if (pv_ui==1 && z>=0) pv_exif(pv_exposure,&item);
        int same_sheet=!repaint && z<0 && lastz<0 && last>=0 && pos/9==last/9;
        int redraw_only=same_sheet || (!repaint && pos==last && !z && !lastz && !pv_kind);
        if (repaint) last=-1;
        repaint=0;
        int undecoded=0,detail=0;
        if (!pv_reading()) continue;
        if (z<=0 && v.base.part[0])
        {
            if (!z && pos==v.source && v.sharp)
            {
                /* SET after zoom can return instantly to the same full
                 * preview without a second read of the JPEG. */
                struct pv_frame old=v.spare;
                v.spare=v.base;v.base=old;
                v.warm=pos;
            }
            pv_free(&v.base);v.source=-1;
        }
        if (redraw_only && !pview_bmp && (!pview_page(v.page) ||
            qr_digest(UNCACHEABLE(v.page))!=v.expected)) redraw_only=0;
        if (redraw_only)
        {
            if (!pv_overlay(&item,pos)) {repaint=1;continue;}
        }
        else
        {
            v.stage=4;
            if (z>0 && v.source!=pos)
            {
                v.warm=-1;
                v.sharp=0;
                if (!v.holding && !v.base.part[0] && v.spare.part[0])
                {
                    v.base=v.spare;
                    memset(&v.spare,0,sizeof(v.spare));
                }
                if (!pv_get(&v.base,2))
                {
                    /* A low-memory body may still read detail directly. */
                    v.source=-1;
                }
                else if (last==pos && !lastz && !pv_kind && !pview_bmp && pv_snapshot(&v))
                { v.source=pos;v.sharp=1; }
                else if (last==pos && !lastz && !pv_kind && pview_bmp)
                {
                    pv_frame_copy(&v.base,v.holding?&v.spare:&v.image);
                    v.source=pos;v.sharp=1;
                }
                else if (!item.head && pv_contact(pos,v.total,&v.base,1)) v.source=pos;
                else if (pview_decode(&item,&v.base)) {v.source=pos;v.sharp=1;}
            }
            struct pv_frame *dest=pv_dest(&v);
            pv_kind=0;
            int ok=0;
            if (z<0)
                ok=pv_contact(pos,v.total,dest,0);
            else if (z>0)
            {
                if (v.source==pos)
                {
                    pv_magnify(dest,&v.base,z,pv_x,pv_y);
                    pv_kind=2;detail=1;ok=1;
                }
                else
                {
                    ok=pv_original(&item,dest,z,pv_x,pv_y);
                    if (ok) {pv_kind=3;pv_detail++;}
                }
            }
            else if (v.warm==pos && lab_sized(item.path,item.bytes))
            {
                if (!v.holding)
                {
                    struct pv_frame swap=v.image;
                    v.image=v.spare;v.spare=swap;dest=&v.image;
                }
                if (lastz<=0) ++pv_uses;
                ok=1;
            }
            else if (!item.head && pv_contact(pos,v.total,dest,1))
            {
                ok=1;pv_kind=1;undecoded=1;
            }
            else if (pview_decode(&item,dest)) ok=1;
            v.warm=-1;
            if (!pv_reading()) {last=-1;continue;}
            if (!ok)
            {
                for (int k=0;k<PV_PARTS;k++) memset(dest->part[k],0,PV_PART);
                pv_kind=4;
            }
            v.stage=5;
            int shown=pv_present(&v,&item,pos,dest);
            if (shown<0 || !pv_reading()) {last=-1;repaint=1;continue;}
            if (!shown) {failed=5;break;}
        }
        last=pos;lastz=z;
        v.stage=6;
        pv_presented=1;
        pview_ms=(unsigned)get_ms_clock()-start;
        if (!v.first) v.first=(unsigned)get_ms_clock()-pv_started;
        unsigned stamp=pv_stamp();
        int settle=0,attempted=0;
        while (pv_reading())
        {
            lab_wait_event(LAB_VIEW,settle<5 ? 85:250);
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
                    pv_screen(v.holding?&v.spare:&v.image,&v.colors) &&
                    pv_overlay(&item,pos)) {stamp=pv_stamp();continue;}
                pview_bmp=1;repaint=1;break;
            }
            if (settle<5) ++settle;
            if ((undecoded && settle>=1) || (detail && settle>=4))
            {
                /* Keep the first preview up until all requested pixels
                 * have been produced successfully. Never paint partial data. */
                unsigned before=get_ms_clock();
                struct pv_frame *dest=pv_dest(&v);
                int ok=detail ? pv_original(&item,dest,z,pv_x,pv_y) : pview_decode(&item,dest);
                if (!pv_reading()) break;
                if (ok)
                {
                    pv_kind=detail?3:0;
                    if (detail) ++pv_detail;
                    if (pv_present(&v,&item,pos,dest)<=0) {last=-1;repaint=1;break;}
                    pview_ms=(unsigned)get_ms_clock()-before;
                }
                else
                {
                    /* A failed high-quality read must not trigger an endless
                     * thumbnail/decode loop or expose a partial BMP frame. */
                    if (detail) pv_kind=0;
                    if (pview_bmp)
                    {
                        if (detail) pv_magnify(dest,&v.base,z,pv_x,pv_y);
                        else if (!pv_contact(pos,v.total,dest,1))
                        {
                            if (!pv_reading()) break;
                            pv_kind=4;
                            for (int k=0;k<PV_PARTS;k++) memset(dest->part[k],0,PV_PART);
                        }
                        if (!pv_reading()) break;
                        pv_screen(dest,&v.colors);
                    }
                    pv_overlay(&item,pos);
                }
                undecoded=detail=0;
                stamp=pv_stamp();
            }
            if (settle==5 && !attempted && !z && !pv_kind && !(pview_bmp && v.holding))
            {
                attempted=1;
                pv_warm(&v,pos);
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
