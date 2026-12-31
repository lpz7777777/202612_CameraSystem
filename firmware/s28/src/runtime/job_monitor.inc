/* SPDX-License-Identifier: GPL-2.0-or-later */
static struct menu_entry job_rows[];
static void job_counts(struct menu_display_info *info)
{
    unsigned retry=lab_wait==1 && lab_running;
    for (int i=0;i<Q_SLOTS;i++) if (q_states[i].due) ++retry;
    MENU_SET_VALUE("%d / %d / %d",retry,q_review,q_skipped);
}
static struct recent_photo job_recent(unsigned back)
{
    unsigned key=cli(),end=recent_total;
    struct recent_photo r={0};
    if (back<end) r=recent_photos[(end-1-back)%COUNT(recent_photos)];
    sei(key);
    return r;
}
static void job_format(struct menu_display_info *info,struct recent_photo r)
{
    if (r.number)
    {
        const char *status=r.disposition==2?"Retry preview":
            r.disposition==3?"Check files":r.result==8?"Stopped":
            r.result!=3?"Error":r.raw==CR_SAVED?"JPG+CR2":"JPG";
        MENU_SET_VALUE("#%04d  F%02d  %s  %ds",r.number,r.stock,
                       rbf_translate(status),r.seconds);
    }
    else MENU_SET_VALUE("--");
}
#include "job_center.inc"
static MENU_UPDATE_FUNC(job_metric)
{
    int line=entry-job_rows;
    MENU_SET_ICON(MNI_NEUTRAL,0);
    if (line==0)
    {
        unsigned active=lab_active_number;
        unsigned queue=(unsigned)(lab_tail-lab_head);
        if (active) MENU_SET_VALUE("#%04d  %s %d%s  +%d",active,
            cr_progress?"CR2":"LUT",cr_progress?cr_progress:(unsigned)studio_lab_progress,"%",queue);
        else MENU_SET_VALUE("--   +%d",queue);
    }
    else if (line==1) job_counts(info);
    else job_format(info,job_recent(line-2));
}
#define JOB_METRIC(x) { .name=x, .update=job_metric, .select=studio_read_metric, .icon_type=IT_ACTION }
static struct menu_entry job_rows[]={
    JOB_METRIC("Active / waiting"),JOB_METRIC("Retry / review / skipped"),
    JOB_METRIC("Last job"),JOB_METRIC("Job -1"),JOB_METRIC("Job -2"),
    JOB_METRIC("Job -3"),JOB_METRIC("Job -4"),JOB_METRIC("Job -5"),
    MENU_EOL
};
#undef JOB_METRIC
