/* SPDX-License-Identifier: GPL-2.0-or-later
 * EOS 700D S15. Only the stock selected and verified by S10 is armed.
 * No I/O or image processing in the property or menu callbacks. */
#include "arm-mcr.h"
#include "fileprefix.h"
#include "fio-ml.h"
#include "mem.h"
#include "powersave.h"
#include "color.h"
#include "resume.h"
#include "jstream.h"
extern int ml_started;
static CONFIG_INT("studio.lab.auto",studio_lab_auto,1);
static CONFIG_INT("studio.lab.raw",studio_lab_raw,1);
static CONFIG_INT("studio.lab.burst",studio_lab_burst,0);
static CONFIG_INT("studio.lab.io",studio_lab_io,0);
static CONFIG_INT("studio.lab.align",studio_lab_align,1);
static unsigned lab_chunk_cap(void)
{
    unsigned i=studio_lab_io;
    return i && i<=4 ? 4096u<<i : 65536u;
}
static volatile unsigned cr_progress,cr_recovery;
volatile int studio_lab_state,studio_lab_progress;
static volatile unsigned lab_cancel;
static volatile unsigned lab_notice_at,lab_full_at;
static volatile int lab_paused,job_user_pause;
static int job_center_active(void);
int studio_queue_paused(void) {return job_user_pause;}
int studio_lab_output_mode(void) {return !studio_lab_auto?0:studio_lab_raw?2:1;}
#include "studio_runtime.h"
#include "work_policy.h"
#include "events.inc"
static void rt_observe(void);
static int rt_can_develop(int commit);
static void rt_wait_worker(int commit,unsigned token);
static char lab_output[20];
static int lab_busy(void) {return studio_lab_state==1 || studio_lab_state==2;}
static int lab_stopping(void) {return studio_film_powering_off() || !ml_started;}
#include "power_gate.inc"
static void lab_refresh(void) {if (menu_shown && !lab_stopping()) menu_redraw();}
static void *lab_alloc(unsigned size)
{
    return studio_rt_alloc(ST_RT_LAB,(size+7)&~7u,MEM_LAB);
}
static void *lab_dma(void)
{
    return studio_rt_alloc(ST_RT_LAB,JS_CHUNK_BYTES,MEM_LAB|MEM_DMA);
}
static int lab_exists(const char *name)
{
    uint32_t n;
    return !FIO_GetFileSize(name,&n) || is_dir(name);
}
#include "card_guard.h"
static int lab_sized(const char *name,unsigned length)
{
    uint32_t size=0;
    return !FIO_GetFileSize(name,&size) && size==length;
}
/* Only the worker owns these. Retain pinned blocks solely between
 * consecutive queued jobs, never a photo-pool buffer. */
#include "arena.inc"
static unsigned lab_sum(unsigned,const unsigned char *,unsigned);
#include "lut.inc"
static struct {void *bin; unsigned id; struct lab_arena stream;} lab_spare;
static void lab_discard_spare(void)
{
    lab_lut_free(lab_spare.bin);lab_arena_drop(&lab_spare.stream);
    memset(&lab_spare,0,sizeof(lab_spare));
}
static int lab_active(void)
{
    if (lab_stopping() || studio_film_busy || is_movie_mode() || RECORDING ||
        shooting_mode<SHOOTMODE_P || shooting_mode>SHOOTMODE_M) return 0;
    return studio_film_current_id();
}
struct lab_request {
    int id,manual;
    unsigned token,enqueued,identity,wide,cr_mode;
    unsigned slot,source_bytes,source_id,restart,ready_bytes,ready_sum,seal;
    unsigned ticket_version,sequence,recipe,source_sample,raw_bytes,raw_id,raw_sample;
    char path[32];
};
#define LAB_QSIZE 32
static struct lab_request *lab_queue;
static void studio_queue_init(void *unused)
{
    /* No callback can use a slot until the producer publishes the tail. */
    lab_queue=__mem_malloc(sizeof(*lab_queue)*LAB_QSIZE,MEM_LAB_PIN,__FILE__,__LINE__);
}
INIT_FUNC("studio.queue",studio_queue_init);
static volatile unsigned lab_head,lab_tail;
static volatile int lab_running;
static volatile unsigned q_skipped;
static volatile unsigned q_review;
static volatile unsigned lab_publishing;
static int lab_abort(unsigned token);
static int lab_yield_needed(void);
/* Single writer: film_develop. Lifetime is one boot. Bytes are the
 * observed fall in photo-pool usage on the most recent PLAY release. */
volatile unsigned studio_lab_play_drops,studio_lab_play_resumes;
volatile unsigned studio_lab_play_refused,studio_lab_play_bytes;
static int lab_play_borrowed(void)
{
    /* Do not depend on the order of GUI and shutter notifications. */
    return studio_rt_spare_bytes && (PLAY_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY);
}
static int lab_retry_sources(struct lab_request *j);
#include "job_request.h"
#include "lab_errors.inc"
static void lab_status(int status)
{
    lab_notice_at=get_ms_clock();
    studio_lab_state=status;
    lab_refresh();
}
/* Stable labels avoid exposing a mutable text buffer to the LCD task.
 * Refresh at five-percent intervals, independent of exposure changes. */
int studio_lab_badge(void)
{
    if (cr_recovery) return 28;
    int s=studio_lab_state;
    if (lab_full_at && (unsigned)(get_ms_clock()-lab_full_at)<3000) return 26;
    unsigned count=(unsigned)(lab_tail-lab_head)+1;
    if (s==1) return 1|((count-1)<<8);
    unsigned step=cr_progress;
    if (s==2 && step) return (30+(step-1)/5) | (count<<8);
    if (s==2) return (2+studio_lab_progress/5) | (count<<8);
    if (s<3 || (unsigned)(get_ms_clock()-lab_notice_at)>7500) return 0;
    if (s==3 && lab_diag.raw>1) return lab_diag.raw==12?28:27;
    return s==3?23:s==8?24:25|(lab_error<<8);
}
static void lab_enqueue(struct lab_request *job)
{
    unsigned now=get_ms_clock();
    unsigned flags=cli();
    int queued=0;
    if (lab_queue && (job->manual || job->slot) && lab_tail-lab_head < LAB_QSIZE && job->token==lab_cancel)
    {
        job->enqueued=now;
        lab_queue[lab_tail%LAB_QSIZE]=*job;
        lab_tail++;
        queued=1;
        if (!lab_running) {studio_lab_progress=0;studio_lab_state=1;}
    }
    else if (job->token==lab_cancel) lab_full_at=now;
    unsigned depth=lab_tail-lab_head;
    sei(flags);
    studio_rt_trace(queued?ST_EV_QUEUE:ST_EV_SKIPPED,job->slot,depth);
    if (queued) lab_signal(LAB_WORK);
}
static int lab_take(struct lab_request *job)
{
    unsigned flags=cli();
    int ok=!job_request.action && !job_user_pause && lab_head!=lab_tail;
    if (ok)
    {
        *job=lab_queue[lab_head%LAB_QSIZE];
        lab_head++;
        lab_running=1;
        studio_lab_progress=0;
        studio_lab_state=1;
    }
    sei(flags);
    return ok;
}
/* A physical half-press or JOB_STATE starts a probe only inside an
 * active work slice. The next worker release consumes it once. */
static volatile unsigned lab_probe;
void studio_lab_probe(void)
{
    if (lab_running && !lab_paused && !lab_probe && studio_lab_state==2)
        lab_probe=(unsigned)get_us_clock()|1u;
}
static void lab_handoff(void)
{
    if (!lab_probe) return;
    unsigned flags=cli(),start=lab_probe;
    lab_probe=0;
    sei(flags);
    if (start)
    {
        unsigned elapsed=((unsigned)get_us_clock()|1u)-start;
        if (elapsed>lab_diag.yield_max) lab_diag.yield_max=elapsed;
        ++lab_diag.probes;
    }
}
#include "lab_shot.inc"

static void lab_key(unsigned id,int plus)
{
    if (!plus)
    {
        if (lab_busy())
        {
            unsigned flags=cli();
            lab_cancel++;
            job_user_pause=0;
            lab_head=lab_tail;
            lab_shot_id=0;
            sei(flags);
            lab_signal(LAB_WORK);
            lab_signal(LAB_WATCH);
            lab_status(8);
        }
        else
        {
            studio_lab_auto=!studio_lab_auto;
            config_dirty=1;
            lab_signal(LAB_WATCH);
            lab_status(0);
        }
    }
    else if (!lab_busy() && !studio_film_busy && !lab_stopping())
    {
        struct lab_request job={.manual=1,.id=id,.token=lab_cancel};
        lab_enqueue(&job);
    }
    lab_refresh();
}
static const char *lab_note(char *buf,unsigned n)
{
    if (cr_recovery) return "Check RAW backup";
    int state=studio_lab_state;
    if (!lab_busy() && (unsigned)(get_ms_clock()-lab_notice_at)>16000) state=0;
    if (lab_full_at && (unsigned)(get_ms_clock()-lab_full_at)<3000) return "Queue full";
    if (job_user_pause && (state==1 || state==2)) return "Paused";
    switch (state)
    {
        case 1:return lab_wait==1?"Temporary memory busy":lab_wait==2?"Reopening after menu":"Waiting for idle. Leave Live View.";
        case 2:if (lab_wait==3) return "Return to standby to finish";
               if (cr_progress) return "Writing CR2 preview";
               snprintf(buf,n,"%s  %d%s  [%d]",rbf_translate(lab_paused?"Paused":"Developing"),
                    studio_lab_progress,"%",1+(int)(lab_tail-lab_head));return buf;
        case 3:snprintf(buf,n,"%s  %s",rbf_translate(
                   lab_diag.raw==1?"JPEG and CR2 preview saved":
                   lab_diag.raw==12?"Check RAW backup":
                   lab_diag.raw>1?"JPEG only. Check log":
                   lab_diag.paired?"JPEG saved. PLAY may show RAW":"Saved copy"),lab_output);return buf;
        case 8:return "Development cancelled";
        case 9:return "Use JPEG or RAW+JPEG";
        case 4:case 5:case 6:case 7:case 10:
        {
            int e=lab_error;
            const char *msg=state==10?"Check original backup":
                 e>=43 && e<=46?"JPEG module unavailable":e==75?"Backup already exists":
                 state==6?"No workspace":state==4?"Invalid film data":
                 state==5?"Check source JPEG":e==71?"Check card or space":"Read or write failed";
            snprintf(buf,n,"E%02d  %s",e,rbf_translate(msg));return buf;
        }
    }
    if (studio_lab_auto && (pic_quality&0x60000) && !(pic_quality&0x10000))
        return "Use JPEG or RAW+JPEG";
    return 0;
}

#include "pace.h"
#define LAB_BLOCK 65536
struct lab_io {
    FILE *in,*out;
    unsigned char *dma,*push;
    unsigned have,cursor,pending,capacity;
    unsigned written,token,checksum,readpos,longest;
    unsigned *identity;
    int error,borrowed,measure;
};
static int lab_abort(unsigned token)
{
    return token!=lab_cancel || lab_stopping() || get_shooting_card()!=get_ml_card();
}
/* A deliberate hold stops the developer at existing yield points, never
 * the capture watcher or a file-pair rename. Wake at once on user input.
 * Preserve the release path for entering LV with borrowed photo memory. */
static void job_wait(int commit,unsigned token)
{
    if (job_user_pause) lab_wait_event(LAB_WORK,100);
    else rt_wait_worker(commit,token);
}
static int lab_pause(unsigned token,int commit)
{
    /* Canon owns the LCD throughout quick review and native playback.
     * Never rename the JPEG while the user is viewing it. */
    while (!lab_abort(token))
    {
        lab_handoff();
        if (!job_user_pause && rt_can_develop(commit))
        {
            if (lab_diag.pause_reason) studio_rt_trace(ST_EV_RELEASE,lab_diag.pause_reason,commit);
            lab_diag.pause_reason=0;
            return 1;
        }
        unsigned now=get_ms_clock();
        job_wait(commit,token);
        lab_diag.wait+=(unsigned)get_ms_clock()-now;
    }
    return 0;
}
static unsigned lab_sum(unsigned,const unsigned char *,unsigned);
static void lab_source_id(struct lab_io *io,unsigned char *src,int bytes)
{
    if (!io->identity || bytes<1024) return;
    *io->identity=lab_sum(2166136261u,src,1024);
    io->identity=0;
}
/* Measure only stream transfers. File-system and driver wait are
 * included, preview, metadata and unrelated ML traffic are not. */
static int lab_transfer(struct lab_io *io,void *block,unsigned n,int write)
{
    unsigned start=get_us_clock();
    int r=write ? FIO_WriteFile(io->out,block,n):FIO_ReadFile(io->in,block,n);
    if (!write && r>0) io->readpos+=r;
    unsigned io_time=(unsigned)get_us_clock()-start;
    lab_diag.max_io_us=MAX(lab_diag.max_io_us,io_time);
    if (r>0 && io->measure)
    {
        io->longest=MAX(io->longest,io_time);
        if (write) {lab_diag.wr+=r;lab_diag.write_us+=io_time;}
        else {lab_diag.rd+=r;lab_diag.read_us+=io_time;}
    }
    return r;
}
static int lab_read(void *p,unsigned char *dst,unsigned max)
{
    struct lab_io *io=p;
    if (!max || lab_abort(io->token)) return -1;
    if (io->push && !(io->borrowed&2))
    {
        if (!io->have)
        {
            int n=lab_transfer(io,io->dma,io->capacity,0);
            if (n<=0 || (unsigned)n>io->capacity) {io->error=7;return -1;}
            io->have=n;io->cursor=0;
        }
        unsigned n=MIN(io->have,max);
        memcpy(dst,io->dma+io->cursor,n);
        lab_source_id(io,dst,n);
        io->cursor+=n;io->have-=n;
        return n;
    }
    unsigned need=MIN(max,JS_CHUNK_BYTES);
    int n=lab_transfer(io,io->dma,need,0);
    if (n>0 && (unsigned)n<=need) {memcpy(dst,io->dma,n);lab_source_id(io,dst,n);return n;}
    io->error=7;
    return -1;
}
#include "byte_sum.inc"
static int lab_flush(struct lab_io *io)
{
    if (!io->pending) return 1;
    if (lab_abort(io->token)) return 0;
    if (lab_transfer(io,io->push,io->pending,1)!=(int)io->pending)
    {
        io->error=7;
        return 0;
    }
    io->pending=0;
    return 1;
}
static int lab_write(void *p,const unsigned char *src,unsigned len)
{
    struct lab_io *io=p;
    unsigned done=0;
    while (done<len)
    {
        unsigned size=MIN(io->capacity-io->pending,len-done);
        if (lab_abort(io->token)) return -1;
        memcpy(io->push+io->pending,src+done,size);
        io->checksum=lab_sum(io->checksum,src+done,size);
        io->pending+=size;
        io->written+=size;
        done+=size;
        if (io->pending==io->capacity && !lab_flush(io)) return -1;
    }
    return done;
}

/* A borrowed DMA pair never retains unread bytes across callbacks.
 * This makes it safe to drop both pages after a flush on a mode change. */
static int lab_pages(struct lab_io *io)
{
    io->capacity=JS_CHUNK_BYTES;
    io->dma=studio_rt_alloc(ST_RT_LAB,2*io->capacity,MEM_LAB|MEM_DMA);
    if (!io->dma) return 0;
    io->push=io->dma+io->capacity;
    io->borrowed|=2;
    return 1;
}
/* Re-open the completed, closed file. Confirm every byte, not just the
 * directory entry, before the only code that can rename a camera original. */
static int lab_check_file(struct lab_io *io,const char *name)
{
    if (lab_abort(io->token) || io->written<4 || !lab_sized(name,io->written)) return 0;
    FILE *f=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (!f) return 0;
    unsigned remain=io->written,sum=2166136261u,tail=0;
    while (remain && !lab_abort(io->token))
    {
        if (io->borrowed&2)
        {
            if (lab_yield_needed())
            {
                free(io->dma);io->dma=io->push=0;
                if (!lab_pause(io->token,0)) break;
                /* Borrowed pages can disappear while parked in a native
                 * dialog. No receipt or rename yet. Roll back the temp
                 * and route only a true page denial to memory backoff. */
                if (!lab_pages(io)) {io->error=6;lab_stage=62;break;}
            }
        }
        else if (!lab_pause(io->token,0)) break;
        int n=MIN(remain,io->capacity);
        lab_power_tick(get_ms_clock());
        if (lab_abort(io->token) || FIO_ReadFile(f,io->dma,n)!=n) break;
        if (remain==io->written && (io->dma[0]!=255 || io->dma[1]!=216)) break;
        sum=lab_sum(sum,io->dma,n);
        tail=((n>1?io->dma[n-2]:tail&255)<<8)|io->dma[n-1];
        remain-=n;
    }
    FIO_CloseFile(f);
    return !remain && sum==io->checksum && tail==0xffd9;
}
static int lab_destination(unsigned id,char *tmp,char *final)
{
    static unsigned last[11];
    if (!is_dir("ML/FILM/OUT") && !lab_stopping()) FIO_CreateDirectory("ML/FILM/OUT");
    if (!is_dir("ML/FILM/OUT")) return 0;
    for (int i=0;i<10000 && !lab_stopping();i++)
    {
        unsigned n=++last[id];
        if (n>999999) break;
        snprintf(final,64,"ML/FILM/OUT/%02d%06d.JPG",id,n);
        if (lab_exists(final)) continue;
        snprintf(tmp,64,"ML/FILM/OUT/%02d%06d.TMP",id,n);
        if (!lab_exists(tmp)) return 1;
    }
    return 0;
}
/* The user can delete or replace a JPEG in Canon playback while the
 * worker computes. Recheck its identity immediately before publication. */
static int lab_same_photo(struct lab_request *j)
{
    if (!j->identity) return 0;
    unsigned char *dma=q_buffer(); /* identity needs only 1024 bytes */
    if (!dma) return 0;
    FILE *fp=FIO_OpenFile(j->path,O_RDONLY|O_SYNC);
    int ok=fp && FIO_ReadFile(fp,dma,1024)==1024 && lab_sum(2166136261u,dma,1024)==j->identity;
    if (fp) FIO_CloseFile(fp);
    free(dma);
    return ok;
}
static int lab_publish(struct lab_request *j,const char *tmp,const char *final,
                       unsigned size,unsigned bytes)
{
    if (lab_abort(j->token)) return 7;
    if (j->manual)
    {
        if (!lab_vacant(final) || lab_abort(j->token)) return 7;
        FIO_RenameFile(tmp,final);
        return lab_sized(final,bytes) && !lab_exists(tmp)?3:7;
    }
    /* Only paths preflighted absent by the watcher may enter here.
     * Backup is never removed by ML. Never process manual files in place. */
    char backup[64];
    snprintf(backup,sizeof(backup),"ML/FILM/BACKUP/%s",j->path+8);
    char *leaf=backup+23;
    if (strlen(backup)!=36 || *leaf!='/') return 7;
    *leaf=0;
    if (!is_dir("ML/FILM/BACKUP")) FIO_CreateDirectory("ML/FILM/BACKUP");
    if (!is_dir(backup)) FIO_CreateDirectory(backup);
    int valid=is_dir(backup);
    *leaf='/';
    if (!valid) return 7;
    for (;;)
    {
        lab_wait=3;
        if (!lab_pause(j->token,1) || !studio_lab_auto) return 7;
        lab_wait=0;
        if (!lab_vacant(backup)) return lab_failed(75,7);
        int same=lab_sized(j->path,size) && lab_sized(tmp,bytes) && lab_same_photo(j) && q_source_ok(j,0);
        if (lab_abort(j->token) || !studio_lab_auto) return 7;
        if (!rt_can_develop(1)) continue;
        if (!same) return 7;
        break;
    }
    if (lab_abort(j->token) || !rt_can_develop(1)) return 7;
    FIO_RenameFile(j->path,backup);
    if (lab_exists(j->path)) return lab_failed(76,7);
    if (!lab_sized(backup,size)) return lab_failed(78,10);
    if (!lab_abort(j->token)) FIO_RenameFile(tmp,j->path);
    if (lab_sized(j->path,bytes) && !lab_exists(tmp)) return 3;
    if (lab_vacant(j->path)) FIO_RenameFile(backup,j->path);
    return lab_sized(j->path,size)?lab_failed(77,7):lab_failed(78,10);
}

/* The JPEG module is outside ML/MODULES and loads only on the first
 * request after boot, after Canon has initialized the display and file pools. */
#include "module.h"
static struct {
    void *handle;
    __typeof__(&film_workspace) workspace;
    __typeof__(&film_context_bytes) context;
    __typeof__(&film_resume) resume;
    __typeof__(&film_init) init;
    __typeof__(&film_row) row;
    __typeof__(&js_open) open;
    __typeof__(&js_open_pair) pair;
    __typeof__(&js_read) read;
    __typeof__(&js_write) write;
    __typeof__(&js_finish) finish;
    __typeof__(&js_thumbnail) thumb;
    __typeof__(&js_thumbnail_read) get_thumb;
} lab_jpeg;
extern void *studio_lab_link(char *,void **,int *);
static int lab_codec(void)
{
    if (lab_jpeg.handle) return 1;
    #include "lab_codec.h"
    lab_stage=43;
    char *path="ML/FILM/JSTREAM.MO";
    if (!lab_sized(path,LAB_CODEC_BYTES)) return 0;
    unsigned char *dma=lab_dma();
    FILE *f=dma ? FIO_OpenFile(path,O_RDONLY|O_SYNC):0;
    if (!f) {if (!dma) lab_stage=62;free(dma);return 0;}
    unsigned hash=2166136261u,remain=LAB_CODEC_BYTES;
    while (remain && !lab_stopping())
    {
        int n=MIN(remain,JS_CHUNK_BYTES);
        if (FIO_ReadFile(f,dma,n)!=n) break;
        hash=lab_sum(hash,dma,n);
        remain-=n;
    }
    FIO_CloseFile(f);
    free(dma);
    if (remain || hash!=LAB_CODEC_HASH || lab_stopping()) return 0;
    void *image=0;
    void *handle=studio_lab_link(path,&image,&lab_stage);
    if (!handle) return 0;
    #define BIND_JPEG(field,name) lab_jpeg.field=(__typeof__(&name))module_get_symbol(handle,#name)
    BIND_JPEG(workspace,film_workspace);
    BIND_JPEG(context,film_context_bytes);
    BIND_JPEG(resume,film_resume);
    BIND_JPEG(init,film_init);
    BIND_JPEG(row,film_row);
    BIND_JPEG(open,js_open);
    BIND_JPEG(pair,js_open_pair);
    BIND_JPEG(read,js_read);
    BIND_JPEG(write,js_write);
    BIND_JPEG(finish,js_finish);
    BIND_JPEG(thumb,js_thumbnail);
    BIND_JPEG(get_thumb,js_thumbnail_read);
    #undef BIND_JPEG
    module_unload(handle);
    if (!lab_jpeg.workspace || !lab_jpeg.context || !lab_jpeg.resume || !lab_jpeg.init ||
        !lab_jpeg.row || !lab_jpeg.open || !lab_jpeg.pair || !lab_jpeg.read || !lab_jpeg.write ||
        !lab_jpeg.finish || !lab_jpeg.thumb || !lab_jpeg.get_thumb)
    {
        free(image);
        memset(&lab_jpeg,0,sizeof(lab_jpeg));
        return lab_failed(46,0);
    }
    sync_caches();
    lab_jpeg.handle=image;
    return 1;
}
static int lab_thumbnail(void *arena,void *bin,unsigned id)
{
    unsigned n=lab_jpeg.workspace(160,120);
    unsigned char *data=lab_alloc(160*120*3);
    void *work=lab_alloc(n);
    lab_stage=data && work?53:64;
    int ok=data && work && lab_jpeg.get_thumb(arena,data) &&
        lab_jpeg.init(work,n,bin,lab_lut_len(bin),id,160,120);
    unsigned in=0,out=0;
    while (ok && out<120 && in<240 && !lab_stopping())
    {
        int r=lab_jpeg.row(work,in<120 ? data+480*in:0,data+480*out);
        in++;
        if (r<0) ok=0;
        else out+=r;
    }
    if (ok && out==120 && !lab_stopping()) {lab_stage=54;ok=lab_jpeg.thumb(arena,data,160,120,480);}
    else ok=0;
    free(data);
    free(work);
    return ok;
}
#define LAB_REOPEN 11
#define LAB_PLAY_REOPEN 13
#include "burst.inc"
#include "pause.inc"
#include "cr2_preview.inc"
#include "check_commit.h"
/* On restart cr_copy verifies the complete JPEG against the receipt
 * before swapping any RAW. No second rendering of an already graded JPG. */
static int q_finish_raw(struct lab_request *j)
{
    if (j->restart>=3) return q_finish_checked(j);
    char raw[32];
    if (!lab_pause(j->token,1) || !studio_lab_auto || !studio_lab_raw || cr_recovery ||
        !lab_sized(j->path,j->ready_bytes)) return 8;
    memcpy(raw,j->path,25);memcpy(raw+25,".CR2",5);
    if (!lab_exists(raw)) return 8;
    if (lab_diag.pair_order)
    {
        /* A split must not revive a removed/edited original or an orphan
         * receipt. The copy pass verifies the whole advanced JPEG again. */
        unsigned char *buf=q_buffer();
        char backup[48];
        struct q_entry p,r;
        snprintf(backup,sizeof(backup),"ML/FILM/BACKUP/%s",j->path+8);
        int ok=buf && q_read(j->slot,0,&p,buf) && q_matches(j,&p) &&
           q_read(j->slot,1,&r,buf) && q_matches(j,&r) &&
           r.jpg_bytes==j->ready_bytes && r.jpg_sum==j->ready_sum &&
           q_same(j,backup,0,buf) && q_same(j,raw,1,buf);
        free(buf);
        if (!ok || lab_abort(j->token)) return 8;
    }
    studio_lab_state=2;cr_progress=1;studio_lab_progress=99;
    lab_diag.paired=1;
    unsigned ms=get_ms_clock();
    lab_diag.raw=cr_develop(j,raw,j->ready_bytes,j->ready_sum);
    if (lab_diag.raw==CR_RECOVER) cr_recovery=1;
    lab_diag.raw_ms=(unsigned)get_ms_clock()-ms;
    cr_progress=0;studio_lab_progress=100;
    snprintf(lab_output,sizeof(lab_output),"%s",j->path+17);
    return 3;
}
static int lab_develop(struct lab_request *j)
{
    uint32_t size=0,last=0;
    if (lab_yield_needed()) lab_discard_spare();
    if (!lab_pause(j->token,0)) return 8;
    lab_stage=51;
    if (j->manual && !j->path[0])
    {
        if (lab_exists("ML/FILM/INPUT.JPG"))
            snprintf(j->path,sizeof(j->path),"ML/FILM/INPUT.JPG");
        else if (!lab_path(j->path,0)) return 5;
    }
    last=lab_settled_size(j->slot,j->ticket_version,j->source_bytes,
                         (unsigned)get_ms_clock()-j->enqueued,j->manual);
    for (int i=0;i<20;i++)
    {
        if (!lab_pause(j->token,0)) return 8;
        if (!FIO_GetFileSize(j->path,&size) && size>=128 && size==last)
        {
            lab_diag.settled+=i==0;
            break;
        }
        last=size;
        size=0;
        msleep(160);
    }
    if (!size || size>40u*1024*1024) return 5;
    if (j->slot && !j->ready_bytes && size!=j->source_bytes) return 5;
    lab_stage=71;
    struct card_info *card=get_ml_card();
    if (card->free_space_raw<=0 || card->cluster_size<=0 ||
        (uint64_t)card->free_space_raw*card->cluster_size < 72u*1024*1024) return 7;
    if (lab_abort(j->token)) return 8;
    lab_wait=0;
    studio_lab_progress=0;
    studio_lab_state=2;
    lab_refresh();
    lab_power_tick(get_ms_clock());
    char tmp[64],final[64];
    int status=6,created=0;
    j->identity=0;
    struct lab_io io={.token=j->token,.checksum=2166136261u,.identity=&j->identity,.measure=1};
    struct lab_arena stream={0};
    unsigned arena_bytes=JS_ARENA_BYTES;
    struct lab_filter filter={.id=j->id};
    unsigned w=0,h=0,n=0;
    studio_trim_graphics();
    lab_memory();
    if (lab_abort(j->token)) return 8;
    lab_diag.before_small=lab_diag.small;
    if (!lab_codec()) {status=lab_stage>=60?6:7;goto done;}
    if (lab_yield_needed()) {status=LAB_REOPEN;goto done;}
    lab_memory();
    lab_stage=61;
    if (!lab_arena_take(&stream,&lab_spare.stream,j->wide,&io.borrowed,&lab_diag.reused)) goto done;
    arena_bytes=stream.bytes;
    lab_diag.split=!!stream.second;
    lab_stage=62;
    lab_diag.kib=arena_bytes/1024u;
    for (io.capacity=MIN((unsigned)LAB_BLOCK,lab_chunk_cap());io.capacity>=JS_CHUNK_BYTES;io.capacity/=2)
    {
        io.dma=studio_rt_alloc(ST_RT_LAB,2*io.capacity,MEM_DMA|MEM_LAB_PIN);
        if (io.dma) break;
    }
    if (!io.dma && !lab_pages(&io)) goto done;
    io.push=io.dma+io.capacity;
    lab_diag.mode|=io.borrowed;
    lab_diag.block=io.capacity;
    if (lab_spare.bin && lab_spare.id==(unsigned)j->id && !j->manual)
    {
        filter.bin=lab_spare.bin;lab_spare.bin=0;filter.pin=1;
        lab_diag.reused+=2;
    }
    else
    {
        lab_discard_spare();
        filter.bin=lab_get_lut(j->id,&lab_stage,&filter.pin,io.dma);
    }
    if (!filter.bin) {status=lab_stage==63?6:4;goto done;}
    lab_diag.lut_parts=lab_lut_parts(filter.bin);
    if (!j->manual && (!j->slot || !q_lut_ok(j,filter.bin))) {lab_stage=42;status=4;goto done;}
    if (lab_yield_needed()) {status=LAB_REOPEN;goto done;}
    void *arena=lab_aligned(stream.first);
    io.in=FIO_OpenFile(j->path,O_RDONLY|O_SYNC);
    status=5;
    lab_stage=51;
    if (!io.in) goto done;
    lab_stage=52;
    if (lab_abort(j->token)) goto done;
    if (!(stream.second ?
          lab_jpeg.pair(arena,lab_aligned(stream.second),lab_read,lab_write,&io,&w,&h) :
          lab_jpeg.open(arena,arena_bytes,lab_read,lab_write,&io,&w,&h))) goto done;
    n=lab_jpeg.workspace(w,h);
    if (!n || w>5184 || h>3456) goto done;
    /* For an in-place result the camera thumbnail must also be usable. */
    if (j->slot && j->identity!=j->source_id) goto done;
    if (lab_play_borrowed()) {status=LAB_PLAY_REOPEN;goto done;}
    unsigned thumb_at=get_us_clock();
    if (!j->manual && !lab_thumbnail(arena,filter.bin,j->id))
    {
        if (lab_stage==64) status=6;
        goto done;
    }
    status=6;
    lab_diag.thumb_us+=(unsigned)get_us_clock()-thumb_at;
    lab_stage=65;
    filter.n=n;filter.w=w;filter.h=h;
    if (lab_play_borrowed()) {status=LAB_PLAY_REOPEN;goto done;}
    if (lab_abort(j->token) || !lab_reserve(&filter)) goto done;
    if (lab_play_borrowed()) {status=LAB_PLAY_REOPEN;goto done;}
    status=4;
    lab_stage=42;
    if (!lab_jpeg.init(filter.work,n,filter.bin,lab_lut_len(filter.bin),j->id,w,h)) goto done;
    status=7;
    lab_stage=72;
    if (lab_play_borrowed()) {status=LAB_PLAY_REOPEN;goto done;}
    if (!lab_destination(j->id,tmp,final) || lab_abort(j->token)) goto done;
    if (lab_play_borrowed()) {status=LAB_PLAY_REOPEN;goto done;}
    io.out=lab_create_new(tmp);
    if (!io.out) goto done;
    created=1;
    status=5;
    unsigned row=0,last_notice=0;
    struct lab_pacer pacer;
    lab_pace_reset(&pacer,get_ms_clock());
    io.longest=0;
    for (unsigned y=0;row<h && y<2*h;y++)
    {
        if (lab_abort(j->token)) goto done;
        lab_handoff();
        if (lab_yield_needed())
        {
            lab_stage=79;
            unsigned pause_at=get_ms_clock(),old_wait=lab_diag.wait;
            int closed=!j->manual && io.in;
            if (closed) { FIO_CloseFile(io.in);io.in=0; }
            int result=lab_yield(&filter,&io,j->token,tmp);
            if (!result && closed)
            {
                if (lab_abort(j->token) || !lab_sized(j->path,size) || !lab_same_photo(j))
                    {status=8;goto done;}
                io.in=FIO_OpenFile(j->path,O_RDONLY|O_SYNC);
                if (!io.in || FIO_SeekSkipFile(io.in,io.readpos,SEEK_SET)!=io.readpos)
                    {status=7;goto done;}
            }
            if (lab_diag.pause_reason) studio_rt_trace(ST_EV_RELEASE,lab_diag.pause_reason,0);
            lab_diag.pause_reason=0;
            lab_diag.wait=old_wait+((unsigned)get_ms_clock()-pause_at);
            if (result) {status=result;goto done;}
            lab_pace_reset(&pacer,get_ms_clock());
            io.longest=0;
        }
        lab_stage=55;
        unsigned char *rgb=filter.rgb;
        unsigned tick=get_us_clock();
        if (y<h && !lab_jpeg.read(arena,rgb)) goto done;
        unsigned t1=get_us_clock();
        lab_diag.dec+=t1-tick;
        int r=lab_jpeg.row(filter.work,y<h ? rgb:0,rgb);
        tick=get_us_clock();
        lab_diag.grade+=tick-t1;
        if (r<0) goto done;
        if (r)
        {
            lab_stage=56;
            if (!lab_jpeg.write(arena,rgb)) goto done;
            row++;
            t1=get_us_clock();
            lab_diag.enc+=t1-tick;
        }
        unsigned now=get_ms_clock();
        int pace=lab_pace(&pacer,now,io.longest,!menu_shown && !CURRENT_GUI_MODE &&
                          gui_state==GUISTATE_IDLE && !lab_probe);
        io.longest=0;
        if (pace==LAB_CREDIT) ++lab_diag.pace_credit;
        if (pace==LAB_SLEEP)
        {
            msleep(10);
            ++lab_diag.pace_pause;
            lab_diag.pace_ms+=(unsigned)get_ms_clock()-now;
        }
        lab_power_tick(now);
        int pct=(int)(row*99/h);
        if (studio_lab_progress!=pct && now-last_notice>350)
        {
            studio_lab_progress=pct;
            lab_refresh();
            last_notice=now;
        }
    }
    unsigned finish_at=get_us_clock();
    lab_stage=57;
    if (lab_abort(j->token) || row!=h || !lab_jpeg.finish(arena) || !lab_flush(&io)) goto done;
    FIO_CloseFile(io.out);io.out=0;
    FIO_CloseFile(io.in);io.in=0;
    lab_diag.finish_us+=(unsigned)get_us_clock()-finish_at;
    status=7;
    unsigned next=(lab_head!=lab_tail && !lab_yield_needed() && !j->manual);
    if (next && filter.pin && lab_queue[lab_head%LAB_QSIZE].id==j->id)
    {
        lab_spare.bin=filter.bin;filter.bin=0;lab_spare.id=j->id;
    }
    lab_release(&filter);
    if (io.borrowed&1) lab_arena_drop(&stream);
    unsigned milestone=get_ms_clock();
    lab_stage=73;
    if (!lab_check_file(&io,tmp) || lab_abort(j->token)) goto done;
    if (next && stream.first && !lab_yield_needed())
    {
        lab_spare.stream=stream;stream=(struct lab_arena){0};
    }
    lab_arena_drop(&stream);free(io.dma);io.dma=0;
    lab_diag.check+=(unsigned)get_ms_clock()-milestone;
    lab_stage=74;
    milestone=get_ms_clock();
    if (!lab_pause(j->token,1)) {status=8;goto done;}
    if (!q_receipt(j,io.written,io.checksum)) {status=7;goto done;}
    lab_publishing=1;
    status=lab_publish(j,tmp,final,size,io.written);
    lab_publishing=0;
    lab_diag.publish+=(unsigned)get_ms_clock()-milestone;
    if (status==3)
    {
        lab_diag.jpg_done=(unsigned)get_ms_clock()-lab_diag.start;
        lab_diag.jpg_work=lab_diag.jpg_done-lab_diag.wait;
        if (!j->manual && !lab_abort(j->token) && strlen(j->path)==29)
        {
            char raw_path[32];
            memcpy(raw_path,j->path,25);
            memcpy(raw_path+25,".CR2",5);
            lab_diag.paired=!!lab_exists(raw_path);
            if (j->cr_mode==1 && !lab_diag.paired) lab_diag.raw=CR_CHANGED;
            if (lab_diag.paired && j->cr_mode && studio_lab_raw && !cr_recovery)
            {
                if (w==5184 && h==3456 && lab_split(j,io.written,io.checksum))
                {
                    status=LAB_SPLIT;
                    goto done;
                }
                milestone=get_ms_clock();
                cr_progress=1;
                lab_refresh();
                lab_diag.raw=j->cr_mode==1 && w==5184 && h==3456
                    ? cr_develop(j,raw_path,io.written,io.checksum) : 2;
                if (lab_diag.raw==CR_RECOVER) cr_recovery=1;
                lab_diag.raw_ms=(unsigned)get_ms_clock()-milestone;
                cr_progress=0;
            }
        }
        snprintf(lab_output,sizeof(lab_output),"%s",j->manual?final+12:j->path+17);
        studio_lab_progress=100;
    }
done:
    if ((status!=3 && status!=LAB_SPLIT) || lab_head==lab_tail || lab_yield_needed()) lab_discard_spare();
    if (status==6 || io.error==6) lab_memory();
    lab_diag.during_small=GetFreeMemForMalloc();
    if (io.in) FIO_CloseFile(io.in);
    if (io.out) FIO_CloseFile(io.out);
    unsigned photo_before=studio_rt_spare_bytes;
    if (status==LAB_REOPEN && lab_play_borrowed()) status=LAB_PLAY_REOPEN;
    free(io.dma);lab_arena_drop(&stream);lab_release(&filter);
    if (status==LAB_PLAY_REOPEN && !io.error)
        return lab_after_play(j,size,photo_before,created?tmp:0,io.written-io.pending,filter.ctx_tmp);
    if (created && status!=LAB_SPLIT && status!=3 && status!=10 &&
        q_allowed() && !PLAY_MODE && CURRENT_GUI_MODE!=GUIMODE_PLAY) FIO_RemoveFile(tmp);
    if (status==3 || status==10 || status==LAB_SPLIT) return status;
    if ((status==5 || (status==6 && lab_stage==54)) && !io.error && arena_bytes<JS_ARENA_BYTES &&
        lab_stage>=52 && lab_stage<=56 && !lab_abort(j->token))
    {
        j->wide=1;
        return LAB_REOPEN;
    }
    if (io.error) {lab_stage=io.error==7?70:lab_stage;status=io.error;}
    return lab_abort(j->token)?8:status;
}
#include "recent.inc"
#include "pressure.inc"
static void lab_developer(void *unused)
{
    studio_event_listen(ST_CH_WORK);
    for (;;)
    {
        if (lab_stopping() || lab_head==lab_tail || job_request.action || job_user_pause)
        {
            lab_discard_spare();
            lab_wait_event(LAB_WORK,2000);
        }
        struct lab_request job;
        if (lab_stopping() || !lab_take(&job)) continue;
        memset(&lab_diag,0,sizeof(lab_diag));
        lab_active_number=lab_number(&job);
        job_current=job_code(&job);
        lab_stage=0;lab_error=0;
        lab_probe=0;
        lab_diag.start=get_ms_clock();
        lab_join(&job,lab_diag.start);
        studio_rt_trace(ST_EV_BEGIN,job.slot,job.id);
        int result;
        for (;;)
        {
            result=job.ready_bytes?q_finish_raw(&job):lab_develop(&job);
            lab_paused=0;
            if (result==LAB_REOPEN)
            {
                lab_wait=2;
                lab_diag.reopens++;
            }
            else if (result==6 && job.slot && !job.manual && !job.ready_bytes && job.restart<3)
            {
                lab_discard_spare();
                int retry=lab_pressure_wait(&job);
                if (retry>0) continue;
                result=retry<0?lab_failed(79,7):8;
                break;
            }
            else if (result==6 && !studio_lab_progress && lab_diag.tries<2)
            {
                lab_wait=1;
                lab_diag.tries++;
            }
            else break;
            studio_rt_trace(ST_EV_RETRY,lab_stage,lab_wait);
            lab_discard_spare();
            lab_status(1);
            msleep(lab_wait==1?600*lab_diag.tries:100);
            if (!lab_pause(job.token,0)) {result=8;break;}
        }
        lab_handoff();
        lab_wait=0;
        if (result==LAB_SPLIT)
        {
            /* No OK, no retirement and no second JPEG. The sealed
             * continuation will emit this photo's sole completion log. */
            studio_rt_trace(ST_EV_QUEUE,job.slot,lab_tail-lab_head);
            lab_active_number=0;job_current=0;lab_running=0;
            lab_status(job.token==lab_cancel?1:8);
            continue;
        }
        if (result!=3) lab_discard_spare();
        if (result!=3 && result!=8) lab_error=lab_stage;
        studio_rt_trace(ST_EV_END,result,(lab_diag.raw<<16)|(result==3?0:lab_stage));
        /* JPEG success alone does not imply successful publication of a
         * requested paired CR2. Never schedule the JPEG a second time. */
        if (job.slot && job.token==lab_cancel && !lab_stopping() && q_allowed())
        {
            int complete=result==3 && (job.cr_mode!=1 || lab_diag.raw==CR_SAVED);
            if (complete) { lab_diag.outcome=1; q_retire(&job); }
            else if (result==3 && (lab_diag.raw==CR_MEMORY || lab_diag.raw==CR_IO)
                     && q_defer(&job))
            {
                lab_diag.outcome=2;
                studio_rt_trace(ST_EV_RETRY,job.slot,lab_diag.raw);
                lab_signal(LAB_WATCH);
            }
            else
            {
                lab_diag.outcome=3;
                q_mark_review(job.slot);
            }
        }
        if (result!=8) lab_record(&job,result);
        lab_remember(&job,result);
        lab_active_number=0;
        job_current=0;
        lab_running=0;
        if (result==3 && lab_head!=lab_tail) lab_status(1);
        else lab_status(result);
    }
}
TASK_CREATE("film_develop",lab_developer,0,0x1e,0x8000);
