/* SPDX-License-Identifier: GPL-2.0-or-later
 * Read-only, sampled when the Debug submenu is rendered. No extra task.
 * The values are for real transfers, not a file benchmark. */
extern volatile unsigned studio_paint_full,studio_paint_part,studio_paint_ms,studio_dial_ms,studio_paint_px;
extern int studio_cpu_sample(void);
static struct menu_entry studio_stats[];
static MENU_SELECT_FUNC(studio_read_metric) {}
static unsigned studio_speed(unsigned bytes,unsigned us)
{
    return us>=1000 ? bytes/(us/1000) : 0; /* decimal kB/s */
}
static MENU_UPDATE_FUNC(studio_metric)
{
    unsigned n=studio_paint_part, total=studio_paint_full+n;
    MENU_SET_ICON(MNI_NEUTRAL,0);
    switch (entry-studio_stats)
    {
        case 0:
        {
            int cpu=studio_cpu_sample();
            if (cpu>=0) MENU_SET_VALUE("%d%%",cpu);
            else MENU_SET_VALUE("--");
            break;
        }
        case 1:MENU_SET_VALUE("%d / %d KiB",GetFreeMemForAllocateMemory()/1024,studio_lab_max_region()/1024);break;
        case 2:if (studio_dial_ms!=~0u) MENU_SET_VALUE("%d / %d ms",studio_paint_ms,studio_dial_ms);
               else MENU_SET_VALUE("%d / -- ms",studio_paint_ms);
               break;
        case 3:MENU_SET_VALUE("%d%s  %d px",total?(unsigned)(((uint64_t)n*100)/total):0,"%",studio_paint_px);break;
        case 4:MENU_SET_VALUE("%d / %d kB/s",studio_speed(lab_diag.rd,lab_diag.read_us),
                              studio_speed(lab_diag.wr,lab_diag.write_us));break;
        case 5:MENU_SET_VALUE("%d / %d / %d ms",lab_diag.dec/1000,lab_diag.grade/1000,lab_diag.enc/1000);break;
        case 6:MENU_SET_VALUE("%d / %d ms",lab_diag.check,lab_diag.wait);break;
        case 7:MENU_SET_VALUE("%d / %d  %d ms",pview_hits,pview_fallbacks,pview_ms);break;
        case 8:MENU_SET_VALUE("%d / %d / %d",lab_wakes[0],lab_wakes[1],lab_wakes[2]);break;
    }
}
#define ST_STATS(x) { .name=x, .update=studio_metric, .select=studio_read_metric, .icon_type=IT_ACTION }
static struct menu_entry studio_stats[]={
    ST_STATS("CPU load"), ST_STATS("Free / largest"), ST_STATS("Paint / dial"),
    ST_STATS("Partial / pixels"), ST_STATS("SD read / write"), ST_STATS("Decode / LUT / encode"),
    ST_STATS("Verify / wait"), ST_STATS("Cache / JPEG"), ST_STATS("Shot / job / view"),
    MENU_EOL
};
#undef ST_STATS
static struct menu_entry studio_perf[]={
    {.name="Studio performance",.select=menu_open_submenu,.children=studio_stats,
     .help="Read only. Turn dial to refresh. Measured since boot."}
};
