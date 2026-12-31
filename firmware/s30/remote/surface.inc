/* Compact and freeze one frame for the reader. Only menu_redraw_task
 * allocates/frees the six strips. USB copies one packet under BMP_LOCK.
 * Do not hold the lock during transfer or touch the shooting pool. */
volatile unsigned studio_lab_frame;
static unsigned char *rs_lines[6];
static volatile unsigned rs_draw_time;
void studio_lab_expire(int force)
{
    if (!rs_lines[0]) return;
    int drop=0;
    BMP_LOCK(
        if (force || !studio_lab_frame || (unsigned)(get_ms_clock()-rs_draw_time)>8000u)
        {
            studio_lab_frame=0;
            drop=1;
        }
    )
    if (drop) for (unsigned i=0;i<6;i++)
    {
        if (rs_lines[i]) __mem_free(rs_lines[i]);
        rs_lines[i]=0;
    }
}
int studio_lab_pixels(unsigned id,unsigned char *dst,unsigned off,unsigned n)
{
    if (id<2 || off>=345600 || !n || n>16384 || n>345600-off) return 0;
    int ok=0;
    BMP_LOCK(
        if (id==studio_lab_frame)
        {
            while (n)
            {
                unsigned x=off%57600u;
                unsigned count=MIN(n,57600u-x);
                memcpy(dst,rs_lines[off/57600u]+x,count);
                off+=count;
                dst+=count;
                n-=count;
            }
            ok=1;
        }
    )
    return ok;
}
int studio_lab_draw(unsigned id,int (*render)(void))
{
    int ok=0;
    studio_lab_frame=0;
    for (unsigned i=0;i<6;i++) if (!rs_lines[i])
    {
        rs_lines[i]=__mem_malloc(57600,MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__);
        if (!rs_lines[i]) {studio_lab_expire(1);return 0;}
    }
    BMP_LOCK(
        if (dash_canvas && !studio_popup_active() && !ml_shutdown_requested &&
            !lv && !LV_PAUSED && !EXT_MONITOR_CONNECTED)
        {
            dash_refresh=1;
            dash_committed=0;
            studio_bmp_target(dash_canvas);
            bmp_fill(COLOR_BLACK,0,0,720,480);
            if (render) ok=render();
            else
            {
                struct dash_data d=panel_read();
                if (d.theme) panel_render(&d,~0u,1);
                else dash_render(&d);
                ok=1;
            }
            studio_bmp_target(0);
            if (ok)
            {
                for (unsigned y=0;y<480;y++)
                    memcpy(rs_lines[y/80]+720*(y%80),dash_canvas+BMPPITCH*y,720);
                rs_draw_time=get_ms_clock();
                studio_lab_frame=id;
            }
        }
    )
    if (!ok) studio_lab_expire(1);
    return ok;
}
