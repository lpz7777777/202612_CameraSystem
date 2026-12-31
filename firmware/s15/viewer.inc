/* SPDX-License-Identifier: GPL-2.0-or-later */
static int pv_live(void)
{
    return PLAY_MODE && DISPLAY_STATEOBJ && DISPLAY_IS_ON && pview_allowed() &&
           canon_gui_front_buffer_disabled() && !pview_leave;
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
            ok=y==PVIEW_H;
        }
    )
    return ok;
}
static void pv_record(unsigned reason,unsigned addr,unsigned largest,unsigned elapsed)
{
    if (!pview_allowed() || lab_shooting || lab_running || get_shooting_card()!=get_ml_card()) return;
    const char *name="ML/FILM/VIEW.LOG";
    uint32_t n=0;
    int exists=!FIO_GetFileSize(name,&n);
    if (n>64000 || (!exists && lab_exists(name))) return;
    char line[192];
    snprintf(line,sizeof(line),"S15 V%02d bmp=%d max=%d page=%x hits=%d fallback=%d open=%d last=%d\r\n",
        reason,pview_bmp,largest,addr,pview_hits,pview_fallbacks,elapsed,pview_ms);
    FILE *fp=exists?FIO_OpenFile(name,O_RDWR|O_SYNC):FIO_CreateFile(name);
    if (!fp) return;
    if (!n || FIO_SeekSkipFile(fp,0,SEEK_END)==n) FIO_WriteFile(fp,line,strlen(line));
    FIO_CloseFile(fp);
}
static void pview_show(void)
{
    extern int studio_dashboard_event(int key);
    int host=0,owned=0,failed=0,holding=0;
    unsigned open_at=get_ms_clock(),first=0,largest=0;
    uintptr_t page=0;
    uint32_t expected=0;
    unsigned char *colors=0;
    struct pv_frame image={0},next_image={0};
    pview_bmp=0;
    for (int i=0;i<75 && !pview_leave && !lab_play_ready();i++) msleep(20);
    if (pview_leave || !pview_allowed() || !studio_shoot_dialog()) goto close;
    if (!lab_play_ready()) {failed=1;goto close;}
    unsigned total=pview_total;
    pview_count=MIN(total,PVIEW_MAX);
    studio_dashboard_event(BGMT_PLAY);
    studio_trim_graphics();
    if (!pview_allowed() || pview_leave) goto close;
    SetGUIRequestMode(GUIMODE_PLAY);
    /* Playback often changes pages twice (thumbnail, then full decode).
     * Do not require a specific YUV address for reading the image. */
    int stable=0,visible=0;
    for (int i=0;i<125 && !pview_leave && pview_allowed();i++)
    {
        uintptr_t next=qr_page();
        if (PLAY_MODE && DISPLAY_STATEOBJ && DISPLAY_IS_ON)
        {
            if (next==page && pview_page(next)) stable++;
            else stable=0;
            page=next;
            if (stable>=3 || ++visible>=14) break;
        }
        else stable=visible=0;
        msleep(20);
    }
    if (pview_leave || !pview_allowed()) goto close;
    if (!PLAY_MODE || !DISPLAY_STATEOBJ || !DISPLAY_IS_ON) {failed=2;goto close;}
    largest=studio_lab_max_region();
    if (!pv_get(&image,0)) {failed=3;goto close;}
    /* The ordinary menu backend clears the entire display on success
     * and can be temporarily unavailable even in PLAY. We already own
     * the bounded ML bitmap and validate YUV separately on every swap. */
    if (!pview_allowed() || pview_leave || !PLAY_MODE) goto close;
    pview_bmp=stable<3 || !pview_page(page);
    host=1;
    canon_gui_disable_front_buffer();
    owned=1;
    while (pv_live())
    {
        int pos=pview_pos;
        unsigned start=get_ms_clock();
        unsigned flags=cli();
        struct pview_item item=pview_saved[(total-1-pos)%PVIEW_MAX];
        sei(flags);
        if (total!=pview_total) break;
        if (holding && !pv_get(&next_image,1))
        {
            if (pview_page(page)) pview_swap(page,&image,expected);
            holding=0;
        }
        struct pv_frame *dest=holding?&next_image:&image;
        if (!pview_decode(&item,dest))
        {
            if (!pview_leave && pos!=pview_pos) continue;
            if (!pview_leave) failed=4;
            break;
        }
        if (!pv_live()) break;
        if (pos!=pview_pos) continue;
        if (!pview_bmp)
        {
            if (!pview_page(page)) pview_bmp=1;
            else
            {
                if (!holding) expected=qr_digest(UNCACHEABLE(page));
                if (!pview_swap(page,dest,expected))
                {
                    /* The page may have switched midway. Part of dest
                     * could now contain the original. Decode afresh. */
                    pview_bmp=1;
                    continue;
                }
                holding=1;
                expected=qr_digest(UNCACHEABLE(page));
            }
        }
        if (pview_bmp && !pv_screen(dest,&colors))
        {
            if (!pview_leave) failed=5;
            break;
        }
        if (!pv_live()) break;
        BMP_LOCK(
            bmp_fill(COLOR_BLACK,0,0,720,PVIEW_Y);
            bmp_fill(COLOR_BLACK,0,480-PVIEW_Y,720,PVIEW_Y);
            pview_label(&item,pos);
        )
        pview_ms=(unsigned)get_ms_clock()-start;
        if (!first) first=(unsigned)get_ms_clock()-open_at;
        /* Sense native page changes during initial settling, then use
         * timed input signals. No digest scans while idle. */
        int settle=0;
        while (pos==pview_pos && pv_live())
        {
            lab_wait_event(LAB_VIEW,settle<4 ? 100:320);
            if (!pview_bmp && pv_live() && pos==pview_pos &&
                (!pview_page(page) || (settle<4 && qr_digest(UNCACHEABLE(page))!=expected)))
            {
                pview_bmp=1;
                break;
            }
            if (settle<4) ++settle;
        }
    }
    if (holding && pview_page(page) && canon_gui_front_buffer_disabled())
    {
        BMP_LOCK(bmp_fill(COLOR_BLACK,0,0,720,480);)
        pview_swap(page,&image,expected);
    }
close:
    free(colors);
    pv_free(&next_image);
    pv_free(&image);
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
        for (int i=0;i<30 && !PLAY_MODE && pview_allowed();i++) msleep(30);
        if (PLAY_MODE && pview_allowed()) msleep(200);
    }
    if (failed && !pview_leave && pview_allowed())
        NotifyBox(1600,"%s V%02d",rbf_translate("Viewer failed"),failed);
    if (first || failed) pv_record(failed,page,largest,first);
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
