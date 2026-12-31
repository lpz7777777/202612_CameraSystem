/* A newly saved camera JPEG is eligible only if this boot observed the
 * exact pathname vacant BEFORE a shutter job and verified file number +1.
 * Never scan DCIM, never infer a shot from a pre-existing JPEG, never use
 * latest-file logic for in-place development. */
static volatile unsigned lab_shot_id,lab_job_serial,lab_job_done;
static volatile int lab_shooting;
static unsigned lab_shot_token;
void studio_lab_job(unsigned state)
{
    if (state && !lab_shooting)
    {
        lab_shooting=1;
        ++lab_job_serial;
        lab_shot_token=lab_cancel;
        lab_shot_id=studio_lab_auto ? lab_active():0;
        if (lab_shot_id && !(pic_quality&0x10000)) lab_shot_id=0;
    }
    if (!state && lab_shooting)
    {
        lab_shooting=0;
        lab_job_done=lab_job_serial;
    }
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
    snprintf(path,64,"%s:/DCIM/%03d%s/%s%04d.JPG",card->drive_letter,dir,suffix,prefix,n);
    return dir*10000+n;
}
static void lab_watch(void *unused)
{
    unsigned preflight=0,armed=0,lastjob=0,since=0,next=0;
    char name[64]={0},probe[64]={0};
    for (;;)
    {
        msleep(100);
        if (lab_stopping() || !studio_lab_auto || is_movie_mode() || RECORDING ||
            is_intervalometer_running())
        {
            preflight=armed=next=0;
            lastjob=lab_job_serial;
            continue;
        }
        if (lab_shooting || lens_info.job_state) continue;
        unsigned serial=lab_job_done;
        if (serial!=lastjob)
        {
            if (!since) since=get_ms_clock();
            unsigned id=lab_shot_id;
            if (preflight && armed+1==serial && id && lab_shot_token==lab_cancel)
            {
                unsigned actual=lab_path(probe,0);
                if (actual==next && streq(name,probe))
                {
                    struct lab_request j={.id=id,.token=lab_shot_token};
                    snprintf(j.path,sizeof(j.path),"%s",name);
                    if (lab_job_serial==serial && !lab_shooting) lab_enqueue(&j);
                }
                else if ((unsigned)(get_ms_clock()-since)<3000) continue;
            }
            preflight=next=since=0;
            lastjob=serial;
        }
        /* Probe once per future pathname. No card polling at idle. */
        unsigned num=lab_path(probe,1);
        if (!num || !lab_active()) {preflight=next=0;continue;}
        if (num!=next || !streq(probe,name))
        {
            next=num;
            snprintf(name,sizeof(name),"%s",probe);
            armed=serial;
            preflight=!lab_exists(name) && lab_job_serial==serial && !lab_shooting;
        }
    }
}
TASK_CREATE("film_watch",lab_watch,0,0x1d,0x3000);
