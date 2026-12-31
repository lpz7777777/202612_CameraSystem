/* SPDX-License-Identifier: GPL-2.0-or-later
 * Bounded session history, including partial completion and verification.
 * A missing menu or log cannot prevent the developer making progress. */
static volatile unsigned lab_active_number,job_current;
static unsigned lab_number(const struct lab_request *j)
{
    if (j->manual || !j->slot) return 0;
    unsigned n=0;
    for (int i=21;i<25;i++) n=n*10+(j->path[i]-'0');
    return n;
}
struct recent_photo {
    unsigned number,seconds,seal,token;
    unsigned char stock,result,raw,disposition,slot,retry,error;
};
static struct recent_photo recent_photos[6];
static volatile unsigned recent_total;
/* Full-metric starting estimates use S22/S23 field shots on the KODAK.
 * Learn active work only. Awaiting a shutter or card recovery is unbounded. */
static unsigned job_jpeg=54,job_raw=19;
static void job_learn(unsigned *avg,unsigned seconds)
{
    if (seconds>=3 && seconds<=300) *avg=(3 * *avg+seconds+2)/4;
}
int studio_lab_eta(void)
{
    if (job_user_pause || lab_paused || lab_diag.pause_reason || lab_stopping()) return 0;
    unsigned head=lab_head,n=lab_tail-head,current=job_current;
    if (n>LAB_QSIZE) return 0;
    unsigned jpg=job_jpeg,raw=job_raw,eta=0;
    if (current)
    {
        unsigned step=cr_progress;
        if (step) eta=(raw*(100u-MIN(step,100u))+99)/100;
        else eta=((current&512)?0:(jpg*(100u-MIN((unsigned)studio_lab_progress,100u))+99)/100)+
                 ((current&256)?raw:0);
    }
    for (unsigned i=0;i<n;i++)
    {
        const struct lab_request *j=lab_queue+((head+i)%LAB_QSIZE);
        if (!j->ready_bytes) eta+=jpg;
        if (j->cr_mode==1) eta+=raw;
    }
    return (head==lab_head)?eta:0;
}
static void lab_remember(const struct lab_request *j,int result)
{
    if (!j->slot) return;
    struct recent_photo r={lab_number(j),((unsigned)get_ms_clock()-lab_diag.start)/1000,
        j->seal,j->token,j->id,result,lab_diag.raw,lab_diag.outcome,j->slot,0,lab_error};
    if (lab_diag.outcome==1)
    {
        if (!j->ready_bytes || lab_diag.pair_order) job_learn(&job_jpeg,(lab_diag.dec+lab_diag.grade+lab_diag.enc+500000u)/1000000u);
        if (r.raw==CR_SAVED && j->restart<3)
            job_learn(&job_raw,(lab_diag.cr_phase[1]+lab_diag.cr_phase[2]+500u)/1000u);
    }
    if (r.disposition==3 && j->restart<3 && j->ticket_version==2)
    {
        if (!j->ready_bytes && (result==6 || (result==7 && lab_error==71))) r.retry=JOB_RETRY_JPG;
        if (result==3 && (r.raw==CR_MEMORY || r.raw==CR_SPACE || r.raw==CR_IO)) r.retry=JOB_RETRY_RAW;
    }
    unsigned index=recent_total%COUNT(recent_photos);
    unsigned key=cli();
    recent_photos[index]=r;
    ++recent_total;
    sei(key);
}
