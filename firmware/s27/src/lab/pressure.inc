/* SPDX-License-Identifier: GPL-2.0-or-later
 * The worker still owns the current request. It is never put back at the
 * tail, so neither a full queue nor a second notification can overtake it.
 * No file handles, JPEG pointers, LUTs, or DMA pages survive this sleep.
 * The capture watcher, pending tickets and camera inputs remain live. */
static volatile unsigned lab_resume_epoch;

/* A failure here is not permission to recreate a missing original. */
static int lab_retry_sources(struct lab_request *j)
{
    if (!q_allowed() || lab_abort(j->token) || !studio_lab_auto) return 0;
    unsigned char *buf=q_buffer();
    if (!buf) return 2;
    char path[48];
    struct q_entry r;
    int valid=q_read(j->slot,0,&r,buf) && q_matches(j,&r);
    if (valid)
    {
        q_name(path,j->slot,1);
        /* Only an interrupted, pre-rename job may already have a JOK.
         * q_receipt will additionally check the newly rendered checksum. */
        if (!lab_vacant(path))
            valid=j->restart==1 && q_read(j->slot,1,&r,buf) && q_matches(j,&r);
    }
    int busy=0;
    if (valid && rt_can_develop(1))
    {
        snprintf(path,sizeof(path),"ML/FILM/BACKUP/%s",j->path+8);
        valid=lab_vacant(path) && q_same(j,j->path,0,buf);
        if (valid && j->cr_mode==1 && rt_can_develop(1))
        {
            memcpy(path+32,".CR2",5);
            valid=lab_vacant(path);
            memcpy(path,j->path,30);
            memcpy(path+25,".CR2",5);
            valid=valid && q_same(j,path,1,buf);
        }
        else if (j->cr_mode==1 && valid) busy=1;
    }
    else if (valid) busy=1;
    free(buf);
    if (lab_abort(j->token) || !studio_lab_auto || !q_allowed()) return 0;
    if (busy || job_user_pause || !rt_can_develop(1)) return 2;
    return valid?1:-1;
}

/* Back off after each actual admission failure. After four retries require
 * real headroom recovery or explicit resume instead of retrying forever.
 * A stable low heap is sampled cheaply, never probed with an allocation. */
static int lab_pressure_wait(struct lab_request *j)
{
    unsigned begin=get_ms_clock(),epoch=lab_resume_epoch;
    unsigned baseline=GetFreeMemForMalloc();
    int base_region=studio_lab_max_region();
    unsigned delay=lab_diag.tries==0?750u:lab_diag.tries==1?2000u:
                   lab_diag.tries==2?5000u:12000u;
    int low=baseline<=16384u,decision=0;
    lab_diag.fail_stage=lab_stage;
    lab_diag.fail_small=lab_diag.small;
    lab_diag.fail_max=lab_diag.region;
    lab_paused=1;
    lab_wait=1;
    studio_rt_trace(ST_EV_RETRY,lab_stage,1);
    lab_status(1);
    unsigned sample_at=begin;
    while (!lab_abort(j->token) && studio_lab_auto)
    {
        unsigned now=get_ms_clock();
        if (job_user_pause || !rt_can_develop(1))
        {
            job_wait(1,j->token);
            continue;
        }
        if ((unsigned)(now-begin)<delay || (int)(now-sample_at)<0)
        {
            lab_wait_event(LAB_WORK,200);
            continue;
        }
        unsigned small=GetFreeMemForMalloc();
        sample_at=now+750u;
        if (small<=16384u) {low=1;continue;}
        if (lab_diag.tries>=4 && !low && lab_resume_epoch==epoch &&
            small<baseline+1024u && studio_lab_max_region()<base_region+16384) continue;
        decision=lab_retry_sources(j);
        if (decision!=2) break;
        decision=0;
    }
    unsigned elapsed=(unsigned)get_ms_clock()-begin;
    lab_diag.pressure_ms+=elapsed;
    lab_diag.wait+=elapsed;
    lab_paused=0;
    lab_wait=0;
    if (decision==1)
    {
        ++lab_diag.tries;
        lab_diag.pause_reason=0;
        studio_rt_trace(ST_EV_RELEASE,lab_stage,lab_diag.tries);
    }
    return decision;
}
