/* SPDX-License-Identifier: GPL-2.0-or-later
 * Snapshot only. SET posts an intent. Only the watch task handles files.
 * Do not use get_current_submenu() in a worker: it can take menu_sem. */
static struct menu_entry job_center_rows[];
static int job_center_active(void)
{
    if (!menu_shown || submenu_level!=1 || edit_mode || menu_help_active ||
        menu_lv_transparent_mode || customize_mode || studio_preview ||
        studio_menu_opening || studio_menu_returning) return 0;
    struct menu *top=get_selected_toplevel_menu();
    struct menu_entry *e=top?get_selected_menu_entry(top):NULL;
    return e && e->children==job_center_rows;
}

static unsigned job_wait_index,job_hist_index,job_confirm_at,job_confirm_epoch;
static struct job_command job_armed,job_displayed[2];
static MENU_SELECT_FUNC(job_center_browse)
{
    unsigned *index=priv?&job_hist_index:&job_wait_index;
    unsigned count=priv?MIN(recent_total,6u):(lab_tail-lab_head);
    if (count) *index=(*index+count+delta)%count;
    job_armed.action=0;
}
static int job_confirmed(struct job_command cmd,unsigned now)
{
    return cmd.action && job_confirm_epoch==studio_rt_epoch &&
           cmd.action==job_armed.action && cmd.index==job_armed.index &&
           cmd.seal==job_armed.seal && cmd.token==job_armed.token && now-job_confirm_at<3000u;
}
/* Only the physical SET select path is permitted to invoke this. */
static MENU_SELECT_FUNC(job_center_command)
{
    if (!job_center_active() || lab_stopping()) return;
    /* Resume must never depend on the watcher: a queued cancellation
     * may itself be waiting for a paused JPEG publication to finish. */
    if (!priv)
    {
        job_user_pause=!job_user_pause;
        if (!job_user_pause) ++lab_resume_epoch;
        lab_signal(LAB_WORK);
    }
    else
    {
        if (job_request.action) return;
        unsigned now=get_ms_clock();
        struct job_command cmd=job_displayed[(unsigned)priv-1];
        if (cmd.action && !job_confirmed(cmd,now))
        {
            job_confirm_at=now;job_confirm_epoch=studio_rt_epoch;job_armed=cmd;
            return;
        }
        if (cmd.action && job_submit(cmd)) lab_signal(LAB_WATCH);
    }
    job_armed.action=0;
}

static const char *job_pause_text(void)
{
    if (job_user_pause) return "Paused";
    if (!lab_running) return NULL;
    if (lab_wait==1) return "Temporary memory busy";
    if (lab_wait==2) return "Reopening after menu";
    if (lab_diag.pause_reason)
        return ((const char *const[]){"","Shutter busy","Camera busy","LiveView","Playback","Menu busy","Stopping"})[lab_diag.pause_reason];
    return NULL;
}

static MENU_UPDATE_FUNC(job_center_update)
{
    MENU_SET_ICON(MNI_NEUTRAL,0);
    unsigned line=(unsigned)entry->priv;
    if (entry->select==job_center_command) line=2+2*line;
    if (entry->select==job_center_browse) line=3+2*line;
    unsigned now=get_ms_clock();
    unsigned n=lab_tail-lab_head;
    if (entry->selected && line!=4 && line!=6) job_armed.action=0;
    if (line==0)
    {
        unsigned current=job_current;
        if (current)
            MENU_SET_VALUE("#%04d  F%02d  %s %d%%",lab_active_number,current&255,
                cr_progress?"CR2":"LUT",cr_progress?cr_progress:(unsigned)studio_lab_progress);
        else MENU_SET_VALUE("--");
    }
    else if (line==1)
    {
        int eta=studio_lab_eta();
        const char *why=job_pause_text();
        if (why) MENU_SET_VALUE("%d  %s",n,rbf_translate(why));
        else if (eta) MENU_SET_VALUE("%d  ~%dm%02ds",n,eta/60,eta%60);
        else MENU_SET_VALUE("%d  --",n);
    }
    else if (line==2)
        MENU_SET_VALUE("SET  %s",rbf_translate(job_user_pause?"Resume":"Pause"));
    else if (line==7)
    {
        if (job_request.action) MENU_SET_VALUE("%s",rbf_translate("Checking"));
        else if (job_answer && now-job_answer_at<4000u)
            MENU_SET_VALUE("%s",rbf_translate(job_answer==JOB_REMOVE?"Kept original":
                job_answer==4?"Check files":"Queued"));
        else job_counts(info);
    }
    else
    {
        struct job_command cmd={0};
        unsigned num=0,id=0,pos=0,count=0,ready=0;
        if (line<5)
        {
            unsigned key=cli();
            count=lab_tail-lab_head;
            if (count)
            {
                if (job_wait_index>=count) job_wait_index=0;
                pos=job_wait_index;
                unsigned i=lab_head+pos;
                const struct lab_request *j=lab_queue+i%LAB_QSIZE;
                num=lab_number(j);id=j->id;ready=!!j->ready_bytes && j->cr_mode==1;
                if (num && !j->ready_bytes && j->ticket_version==2 && j->seal)
                    cmd=(struct job_command){JOB_REMOVE,i,j->seal,j->token};
            }
            sei(key);
            if (line==3)
            {
                if (count) MENU_SET_VALUE("%d/%d  #%04d  F%02d%s",pos+1,count,num,id,ready?" CR2":"");
                else MENU_SET_VALUE("--");
            }
        }
        else
        {
            count=MIN(recent_total,6u);
            if (job_hist_index>=count) job_hist_index=0;
            struct recent_photo r=job_recent(job_hist_index);
            id=r.stock;num=r.number;
            if (r.retry && q_states[r.slot-1].review && r.token==lab_cancel)
                cmd=(struct job_command){r.retry,r.slot,r.seal,r.token};
            if (line==5)
            {
                if (!num) MENU_SET_VALUE("--");
                else if (r.disposition==3)
                    MENU_SET_VALUE("#%04d  F%02d  E%02d R%d",num,id,r.error,r.raw);
                else job_format(info,r);
            }
        }
        if (line==4 || line==6)
        {
            unsigned idx=(line-4)/2;
            job_displayed[idx]=cmd;
            if (entry->selected && !job_confirmed(cmd,now)) job_armed.action=0;
            if (!cmd.action) MENU_SET_VALUE("--");
            else MENU_SET_VALUE("#%04d   %s",num,rbf_translate(job_confirmed(cmd,now)?"SET again":"SET"));
        }
        else if (id && id<COUNT(studio_film_stock)) MENU_SET_HELP("%s",studio_film_stock[id].name);
    }
}
#define JOB_ROW(label,i,func) { .name=label,.priv=(void*)(i),.select=func, \
                                .update=job_center_update,.icon_type=IT_ACTION }
static struct menu_entry job_center_rows[]={
    JOB_ROW("In progress",0,studio_read_metric),
    JOB_ROW("Waiting / ETA",1,studio_read_metric),
    JOB_ROW("Queue control",0,job_center_command),
    JOB_ROW("Waiting shot",0,job_center_browse),
    JOB_ROW("Cancel shot",1,job_center_command),
    JOB_ROW("Recent result",1,job_center_browse),
    JOB_ROW("Retry shot",2,job_center_command),
    JOB_ROW("Retry / review / skipped",7,studio_read_metric),
    MENU_EOL
};
#undef JOB_ROW
#define ST_CENTER_ITEM { .name="Film darkroom",.select=menu_open_submenu,.children=job_center_rows, \
    .help="See queued photos. Pause, resume or retry." }
