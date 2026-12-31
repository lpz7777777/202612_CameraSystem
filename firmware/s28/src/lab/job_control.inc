/* SPDX-License-Identifier: GPL-2.0-or-later
 * Called only from the shot watcher, the sole producer of automatic jobs.
 * No menu task will ever open a PND file or touch a Canon photo.
 */
static int job_cancel_waiting(struct job_command cmd)
{
    unsigned h=lab_head;
    if (cmd.index-h>=lab_tail-h || !lab_queue) return 0;
    struct lab_request j=lab_queue[cmd.index%LAB_QSIZE];
    if (!j.slot || j.manual || j.ready_bytes || cmd.seal!=j.seal || j.token!=cmd.token) return 0;
    char name[48];
    q_name(name,j.slot,1);
    if (!lab_vacant(name)) return 0;
    snprintf(name,sizeof(name),"ML/FILM/BACKUP/%s",j.path+8);
    if (!lab_vacant(name) || !q_source_ok(&j,0) || (j.cr_mode==1 && !q_source_ok(&j,1))) return 0;
    struct q_entry r;
    unsigned char *buf=q_buffer();
    int ok=buf && q_read(j.slot,0,&r,buf) && r.seal==cmd.seal && q_matches(&j,&r);
    free(buf);
    if (!ok || !q_allowed() || cmd.token!=lab_cancel || !rt_can_develop(1)) return 0;
    q_name(name,j.slot,0);
    FIO_RemoveFile(name); /* never remove JOK, JPG or CR2 here */
    if (!q_allowed() || !lab_vacant(name)) return 0;
    q_reset_slot(j.slot);
    /* Consumer is interlocked by the mailbox. Move the prefix right,
     * leaving the producer's tail unchanged, also across UINT_MAX. */
    unsigned key=cli();
    if (cmd.token==lab_cancel && lab_head==h)
    {
        for (unsigned i=cmd.index;i!=h;--i)
            lab_queue[i%LAB_QSIZE]=lab_queue[(i-1)%LAB_QSIZE];
        lab_head++;
        if (lab_head==lab_tail && !lab_running) studio_lab_state=8;
    }
    sei(key);
    return 1;
}
static void job_process_request(void)
{
    struct job_command cmd=job_request;
    int ok=0;
    if (cmd.token==lab_cancel && q_allowed() && rt_can_develop(1))
    {
        if (cmd.action==JOB_REMOVE) ok=job_cancel_waiting(cmd);
        else if ((cmd.action==JOB_RETRY_JPG || cmd.action==JOB_RETRY_RAW) &&
                 cmd.index && cmd.index<=Q_SLOTS && cmd.seal && studio_lab_auto &&
                 q_states[cmd.index-1].review && lab_tail-lab_head<LAB_QSIZE)
            ok=q_restore_job(cmd.index,0,cmd.seal,cmd.action==JOB_RETRY_RAW);
    }
    job_answer=ok?cmd.action:4;
    job_answer_at=get_ms_clock();
    job_request.action=0;
}
