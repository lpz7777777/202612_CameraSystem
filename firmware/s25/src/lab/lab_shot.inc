/* S15. Record events without sleeping, allocating or touching FAT in
 * property callbacks. A job can publish one number, several, or only its
 * final number. Match each with the window of previously vacant names. */
static volatile unsigned lab_shot_id,lab_job_serial,lab_job_done;
static volatile int lab_shooting;
static volatile unsigned lab_shot_token,lab_done_ms;

static volatile unsigned lab_raw_mode;
struct lab_mark {unsigned key,serial,id,token,cr_mode;};
static volatile struct lab_mark lab_marks[LAB_QSIZE];

void studio_lab_job(unsigned state)
{
    if (state && !lab_shooting)
    {
        lab_shooting=1;
        studio_lab_probe();
        rt_observe();
        ++lab_job_serial;
        studio_rt_trace(ST_EV_CAPTURE,lab_job_serial,1);
        lab_shot_token=lab_cancel;
        lab_raw_mode=!studio_lab_raw?0:pic_quality==PICQ_RAW_JPG_LARGE_FINE?1:2;
        lab_shot_id=studio_lab_auto && (pic_quality&0x10000) &&
            !is_intervalometer_running() ? lab_active():0;
    }
    if (!state && lab_shooting)
    {
        lab_done_ms=get_ms_clock();
        lab_job_done=lab_job_serial;
        lab_shooting=0;
        studio_rt_trace(ST_EV_CAPTURE,lab_job_serial,0);
        rt_observe();
        lab_signal(LAB_WATCH);
    }
}
void studio_lab_number(unsigned number,unsigned folder)
{
    if (!number || number>9999 || folder<100 || folder>999 || !lab_job_serial ||
        (!lab_shooting && (unsigned)(get_ms_clock()-lab_done_ms)>3500)) return;
    volatile struct lab_mark *m=&lab_marks[number%LAB_QSIZE];
    m->key=0;
    m->serial=lab_job_serial;
    m->id=lab_shot_id;
    m->token=lab_shot_token;
    m->cr_mode=lab_raw_mode;
    m->key=folder*10000+number;
    if (!lab_shooting) lab_signal(LAB_WATCH);
}
static int lab_dcf_text(const char *s,unsigned n)
{
    if (!s) return 0;
    for (unsigned i=0;i<n;i++)
    {
        unsigned char c=s[i];
        if (c!='_' && !(c>='A' && c<='Z') && !(c>='0' && c<='9')) return 0;
    }
    return !s[n];
}
static unsigned lab_path(char *path,int next)
{
    struct card_info *card=get_shooting_card();
    if (!card || card!=get_ml_card()) return 0;
    int dir=card->folder_number,n=card->file_number;
    if (dir<100 || dir>999 || n<0 || n>9999) return 0;
    if (next && ++n>9999) {dir++; n=1;}
    if (n<1 || dir>999) return 0;
    const char *prefix=get_file_prefix(),*suffix=get_dcim_dir_suffix();
    if (!suffix || !suffix[0]) suffix="CANON";
    if (!prefix || !prefix[0]) prefix="IMG_";
    if (!lab_dcf_text(prefix,4) || !lab_dcf_text(suffix,5)) return 0;
    snprintf(path,32,"%s:/DCIM/%03d%s/%s%04d.JPG",card->drive_letter,dir,suffix,prefix,n);
    return dir*10000+n;
}
static void lab_digits(char *path,unsigned num)
{
    for (int i=24;i>=21;i--) {path[i]='0'+num%10;num/=10;}
}
#include "pending.inc"
#include "job_control.inc"
static void lab_watch(void *unused)
{
    unsigned base=0,armed=0,mask=0,raw_mask=0,checked=0,epoch=0,collected=0;
    char name[64]={0},probe[64]={0};
    studio_event_listen(ST_CH_WATCH);
    int delay=60;
    for (;;)
    {
        lab_wait_event(LAB_WATCH,delay);
        /* Retry a late file number quickly even if Canon drops its property.
         * A populated look-ahead needs no continuous FAT activity. */
        delay=500;
        if (!lab_stopping() && rt_can_develop(1))
        {
            if (!lab_publishing)
            {
                if (job_request.action)
                {
                    job_process_request();
                    lab_signal(LAB_WORK);
                    lab_refresh();
                }
                q_poll();
            }
            if (q_scan<Q_SLOTS && studio_lab_auto) delay=80;
        }
        if (lab_stopping() || !studio_lab_auto || is_movie_mode() || RECORDING ||
            is_intervalometer_running() || epoch!=lab_cancel)
        {
            base=mask=raw_mask=checked=collected=0;
            epoch=lab_cancel;
            armed=lab_job_serial;
            continue;
        }
        if (lab_shooting || lens_info.job_state) continue;
        unsigned serial=lab_job_done;
        if (serial!=lab_job_serial) continue;
        unsigned next=lab_path(probe,1);
        if (!next) {delay=180;continue;}
        if (serial && (unsigned)(get_ms_clock()-lab_done_ms)<3500) delay=90;
        /* A filename prefix/folder change invalidates the entire window.
         * Do not walk an arbitrary gap or search old photos in DCIM. */
        /* FILE_NUMBER may trail JOB_STATE=0, even after an intermediate
         * number has been consumed. Retain the vacancy mask and accept
         * further advances only inside this capture's notification window. */
        int late=serial && serial==collected &&
                 (unsigned)(get_ms_clock()-lab_done_ms)<=3500;
        if (base && next!=base && (serial!=armed || late))
        {
            unsigned current=lab_path(probe,0);
            if (current>=base && current-base<LAB_QSIZE &&
                !memcmp(probe,name,21) && lab_job_serial==serial)
            {
                unsigned count=current-base+1;
                if (count>checked) lab_full_at=get_ms_clock();
                for (unsigned k=0;k<count;k++)
                {
                    if (k>=checked || !(mask&(1u<<k))) continue;
                    unsigned num=base+k;
                    struct lab_mark mark=lab_marks[(num%10000)%LAB_QSIZE];
                    int exact=mark.key==num && (mark.serial>armed || (late && mark.serial==serial)) && mark.serial<=serial;
                    unsigned id=exact?mark.id:lab_shot_id;
                    unsigned token=exact?mark.token:lab_shot_token;
                    if (!id || token!=lab_cancel || (!exact && (serial!=lab_job_serial ||
                        (unsigned)(get_ms_clock()-lab_done_ms)>3500))) continue;
                    struct lab_request j={.id=id,.token=token};
                    j.cr_mode=exact?mark.cr_mode:lab_raw_mode;
                    if (j.cr_mode && !(raw_mask&(1u<<k))) j.cr_mode=2;
                    memcpy(j.path,name,30);
                    lab_digits(j.path,num%10000);
                    q_capture(&j);
                    if (j.slot && !lab_stopping()) lab_enqueue(&j);
                    else if (!j.slot && !lab_stopping())
                    {
                        lab_full_at=get_ms_clock();
                        studio_rt_trace(ST_EV_SKIPPED,num,serial);
                    }
                }
                mask=count==32?0:mask>>count;
                raw_mask=count==32?0:raw_mask>>count;
                checked=checked>count?checked-count:0;
                base=next;armed=serial;collected=serial;
                if (next/10000!=current/10000) base=checked=mask=raw_mask=0;
            }
            else {if (lab_shot_id) lab_full_at=get_ms_clock();base=checked=mask=raw_mask=0;}
            next=lab_path(probe,1);
            if (!next) continue;
        }
        if (serial!=lab_job_serial || lab_shooting) continue;
        if (base!=next || memcmp(name,probe,21))
        {
            base=next;armed=serial;checked=mask=raw_mask=collected=0;
            memcpy(name,probe,30);
        }
        /* Fill the look-ahead at idle, check both names per shot.
         * Always bind a checked slot to the generation preceding exposure. */
        if (checked==LAB_QSIZE || get_halfshutter_pressed() || !lab_active()) continue;
        if (base%10000+checked>9999) continue;
        delay=50;
        for (int step=0;step<4 && checked<LAB_QSIZE;step++)
        {
            unsigned n=base%10000+checked;
            if (n>9999 || lab_stopping() || lab_shooting || get_halfshutter_pressed()) break;
            lab_digits(probe,n);
            int empty=!lab_exists(probe);
            memcpy(probe+25,".CR2",5);
            int raw_empty=empty && !lab_stopping() && !lab_exists(probe);
            memcpy(probe+25,".JPG",5);
            if (serial!=lab_job_serial || lab_shooting || epoch!=lab_cancel) break;
            if (empty) mask|=1u<<checked;
            if (raw_empty) raw_mask|=1u<<checked;
            checked++;
        }
    }
}
TASK_CREATE("film_watch",lab_watch,0,0x1d,0x3000);
