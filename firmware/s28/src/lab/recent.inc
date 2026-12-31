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
/* S26/S27 reference: ~50 s per 6 MiB base JPEG and ~12 s per
 * 24 MiB CR2. Modest, bounded size offsets are computed only from
 * ticketed bytes, never a directory lookup from the GUI. Learn the
 * time at reference size so a heavy ISO burst does not bias light jobs. */
static unsigned job_jpeg=50,job_raw=12;
static int job_bias(unsigned bytes,int raw)
{
    if (bytes<1024u*1024u || bytes>64u*1024u*1024u) return 0;
    int mib=(int)((bytes+524288u)>>20);
    int d=raw?(mib-24)/2:3*(mib-6)/2;
    return d < -5 ? -5 : d>6 ? 6 : d;
}
static unsigned job_seconds(int base,int delta)
{
    return base+delta<3 ? 3u : (unsigned)(base+delta);
}
static unsigned job_code(const struct lab_request *j)
{
    return j->id | ((j->cr_mode==1)<<8) | (!!j->ready_bytes<<9) |
           ((unsigned char)job_bias(j->source_bytes,0)<<16) |
           ((unsigned)(unsigned char)job_bias(j->raw_bytes,1)<<24);
}
static void job_learn(unsigned *avg,unsigned seconds)
{
    if (seconds>=3 && seconds<=300) *avg=(3 * *avg+seconds+2)/4;
}
int studio_lab_eta(void)
{
    if (job_user_pause || lab_paused || lab_diag.pause_reason || lab_stopping()) return 0;
    unsigned head=lab_head,n=lab_tail-head,current=job_current;
    if (n>LAB_QSIZE) return 0;
    unsigned avg=job_jpeg,cr=job_raw,eta=0;
    if (current)
    {
        unsigned jpg=job_seconds(avg,(signed char)(current>>16));
        unsigned raw=job_seconds(cr,(signed char)(current>>24));
        unsigned step=cr_progress;
        if (step) eta=(raw*(100u-MIN(step,100u))+99)/100;
        else eta=((current&512)?0:(jpg*(100u-MIN((unsigned)studio_lab_progress,100u))+99)/100)+
                 ((current&256)?raw:0);
    }
    for (unsigned i=0;i<n;i++)
    {
        const struct lab_request *j=lab_queue+((head+i)%LAB_QSIZE);
        if (!j->ready_bytes) eta+=job_seconds(avg,job_bias(j->source_bytes,0));
        if (j->cr_mode==1) eta+=job_seconds(cr,job_bias(j->raw_bytes,1));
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
        if ((!j->ready_bytes || lab_diag.pair_order) && !lab_diag.tries && !lab_diag.reopens &&
            lab_diag.jpg_work>=3000 && lab_diag.jpg_work<=300000)
            job_learn(&job_jpeg,job_seconds((lab_diag.jpg_work+500u)/1000u,-job_bias(j->source_bytes,0)));
        unsigned raw_ms=lab_diag.cr_phase[1]+lab_diag.cr_phase[2];
        if (r.raw==CR_SAVED && j->restart<3 && raw_ms>=3000 && raw_ms<=300000)
            job_learn(&job_raw,job_seconds((raw_ms+500u)/1000u,-job_bias(j->raw_bytes,1)));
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
