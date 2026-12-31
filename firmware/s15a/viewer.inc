/* SPDX-License-Identifier: GPL-2.0-or-later
 * Studio S15a. File reads, display ownership and user exit are distinct.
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
        *colors=lab_alloc(4096+1024);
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
    char line[256];
    snprintf(line,sizeof(line),"S15a V%02d bmp=%d max=%d page=%x hits=%d fallback=%d open=%d last=%d stage=%d exit=%d repair=%d idle=%d repeat=%d gui=%d/%d\r\n",
        reason,pview_bmp,largest,addr,pview_hits,pview_fallbacks,elapsed,pview_ms,
        stage,pview_leave,repairs,pv_idle,pv_repeat,gui_state,CURRENT_GUI_MODE);
    FILE *fp=exists?FIO_OpenFile(name,O_RDWR|O_SYNC):FIO_CreateFile(name);
    if (!fp) return;
    if (!n || FIO_SeekSkipFile(fp,0,SEEK_END)==n) FIO_WriteFile(fp,line,strlen(line));
    FIO_CloseFile(fp);
}

static void pview_show(void)
{
    int failed=0,holding=0;
    unsigned first=0,largest=0,repairs=0,stage=1,retries=0;
    uintptr_t page=0;
    uint32_t expected=0;
    unsigned char *colors=0;
    struct pv_frame image={0},next_image={0};
    pview_bmp=0;
    pview_ms=0;
    for (int i=0;i<75 && !pview_leave && !lab_play_ready();i++) msleep(20);
    if (pview_leave || !pview_allowed()) goto close;
    if (!lab_play_ready()) {failed=1;goto close;}
    unsigned total=pview_total;
    pview_count=MIN(total,PVIEW_MAX);
    studio_trim_graphics();
    stage=2;
    if (!pv_acquire(1)) {failed=2;goto close;}
    stage=3;
    largest=studio_lab_max_region();
    if (!pv_get(&image,0)) {failed=3;goto close;}
    page=pv_idle ? 0 : qr_page();
    pview_bmp=pv_idle || !pview_page(page);
    while (!pview_leave && pview_allowed())
    {
        if (!pv_live())
        {
            if (!pv_acquire(0)) {failed=6;break;}
            ++repairs;
            if (pv_idle || !pview_page(page)) pview_bmp=1;
        }
        int pos=pview_pos;
        unsigned start=get_ms_clock();
        unsigned flags=cli();
        struct pview_item item=pview_saved[(total-1-pos)%PVIEW_MAX];
        sei(flags);
        if (total!=pview_total) {failed=7;break;}
        if (holding && !pv_get(&next_image,1))
        {
            if (pv_live() && pview_page(page)) pview_swap(page,&image,expected);
            holding=0;
        }
        struct pv_frame *dest=holding?&next_image:&image;
        stage=4;
        if (!pview_decode(&item,dest))
        {
            if (!pview_leave && pos!=pview_pos) continue;
            if (!pview_leave) failed=4;
            break;
        }
        if (pos!=pview_pos) continue;
        stage=5;
        if (!pv_live())
        {
            if (!pv_acquire(0)) {failed=6;break;}
            ++repairs;
        }
        if (pv_idle || !pview_page(page)) pview_bmp=1;
        if (!pview_bmp)
        {
            if (!holding) expected=qr_digest(UNCACHEABLE(page));
            if (!pview_swap(page,dest,expected))
            {
                /* A half-swapped frame must be decoded again. */
                pview_bmp=1;
                continue;
            }
            holding=1;
            expected=qr_digest(UNCACHEABLE(page));
        }
        /* In bitmap mode keep the decoded frame for a cheap repaint. */
paint:
        if (pview_leave || !pview_allowed()) break;
        if (pos!=pview_pos) continue;
        uint8_t *painted=0;
        if (!pview_bmp || pv_screen(dest,&colors))
        {
            BMP_LOCK(
                if (pv_live() && (pview_bmp || pview_page(page)))
                {
                    painted=bmp_vram();
                    if (painted)
                    {
                        bmp_fill(COLOR_BLACK,0,0,720,PVIEW_Y);
                        bmp_fill(COLOR_BLACK,0,480-PVIEW_Y,720,PVIEW_Y);
                        pview_label(&item,pos);
                    }
                }
            )
        }
        if (!painted || !pv_live() || painted!=bmp_vram())
        {
            if (++retries>4 || (pview_bmp && !colors)) {failed=5;break;}
            if (!pv_acquire(0)) {failed=6;break;}
            ++repairs;
            if (pview_bmp) goto paint;
            pview_bmp=1;
            continue;
        }
        retries=0;
        stage=6;
        pv_presented=1;
        pview_ms=(unsigned)get_ms_clock()-start;
        if (!first) first=(unsigned)get_ms_clock()-pv_started;
        unsigned stamp=pv_stamp();
        int settle=0;
        while (pos==pview_pos && !pview_leave && pview_allowed())
        {
            lab_wait_event(LAB_VIEW,settle<4 ? 100:300);
            if (pview_leave || pos!=pview_pos || !pview_allowed()) break;
            int lost=!pv_live();
            if (lost && !pv_acquire(0)) {failed=6;goto close;}
            int changed=!pview_bmp && (pv_idle || !pview_page(page) ||
                (settle<4 && qr_digest(UNCACHEABLE(page))!=expected));
            if (lost || changed || stamp!=pv_stamp())
            {
                ++repairs;
                start=get_ms_clock();
                if (pview_bmp) goto paint;
                /* A YUV swap left native pixels in dest. Read our verified
                 * photo again before choosing the independent BMP layer. */
                pview_bmp=1;
                break;
            }
            if (settle<4) ++settle;
        }
    }
close:
    /* Only restore a page if the original host still owns precisely
     * the image we installed. Never swap an old picture onto a new page. */
    if (holding && !pv_idle && pview_page(page) && canon_gui_front_buffer_disabled())
    {
        BMP_LOCK(bmp_fill(COLOR_BLACK,0,0,720,480);)
        pview_swap(page,&image,expected);
    }
    int owned=pv_owned;
    pv_owned=0;
    if (owned && !menu_shown) canon_gui_enable_front_buffer(!lab_stopping());
    free(colors);
    pv_free(&next_image);
    pv_free(&image);
    /* Only an explicit MENU/half-shutter can close Canon playback.
     * PLAY again and all soft failures leave native playback running. */
    if (pview_leave==1 && !lab_stopping() && !lv && !lens_info.job_state &&
        (PLAY_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY))
    {
        SetGUIRequestMode(0);
        for (int i=0;i<40 && !lab_stopping() && (PLAY_MODE || CURRENT_GUI_MODE);i++) msleep(30);
    }
    if (!pview_leave && !failed && !first) failed=6;
    if ((pview_leave==2 || (failed && !pview_leave)) && pview_allowed() &&
        !CURRENT_GUI_MODE && gui_state==GUISTATE_IDLE)
    {
        SetGUIRequestMode(GUIMODE_PLAY);
        for (int i=0;i<30 && !PLAY_MODE && pview_allowed();i++) msleep(30);
    }
    if (failed && !pview_leave && pview_allowed())
        NotifyBox(1600,"%s V%02d",rbf_translate("Viewer failed"),failed);
    pv_record(pview_leave?0:failed,page,largest,first,repairs,stage);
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
