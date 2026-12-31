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
volatile int studio_lab_state,studio_lab_progress;
static volatile unsigned lab_cancel,pview_total;
static volatile unsigned lab_notice_at,lab_full_at;
static volatile int lab_viewing,lab_safe,lab_paused;
#include "lcd.inc"
#include "events.inc"
struct lab_cache;
static void lab_play_saved(const char *path,unsigned bytes,unsigned checksum,unsigned id,const struct lab_cache *cache);
static char lab_output[20];
static int lab_busy(void) {return studio_lab_state==1 || studio_lab_state==2;}
static int lab_stopping(void) {return studio_film_powering_off() || !ml_started;}
static void lab_refresh(void) {if (menu_shown && !lab_stopping()) menu_redraw();}
static void *lab_alloc(unsigned size)
{
    return __mem_malloc((size+7)&~7u,MEM_LAB,__FILE__,__LINE__);
}
static void *lab_dma(void)
{
    return __mem_malloc(JS_CHUNK_BYTES,MEM_LAB|MEM_DMA,__FILE__,__LINE__);
}
static int lab_exists(const char *name)
{
    uint32_t n;
    return !FIO_GetFileSize(name,&n) || is_dir(name);
}
static int lab_sized(const char *name,unsigned length)
{
    uint32_t size=0;
    return !FIO_GetFileSize(name,&size) && size==length;
}
/* Only the worker owns these. Retain pinned blocks solely between
 * consecutive queued jobs, never a photo-pool buffer. */
static struct {void *bin,*raw; unsigned id,bytes;} lab_spare;
static void lab_discard_spare(void)
{
    free(lab_spare.bin);free(lab_spare.raw);
    memset(&lab_spare,0,sizeof(lab_spare));
}
static void *lab_get_lut(unsigned id,int *error,int *pin)
{
    if (error) *error=41;
    if (!id || id>10 || lab_stopping()) return 0;
    char name[32];
    snprintf(name,sizeof(name),"ML/FILM/%02d.BIN",id);
    if (!lab_sized(name,FILM_BIN_SIZE)) return 0;
    unsigned char *bin=pin?__mem_malloc(FILM_BIN_SIZE,MEM_LAB_PIN,__FILE__,__LINE__):0;
    if (pin) *pin=!!bin;
    if (!bin) bin=lab_alloc(FILM_BIN_SIZE);
    unsigned char *io=lab_dma();
    if (error && (!bin || !io)) *error=63;
    FILE *f=bin && io ? FIO_OpenFile(name,O_RDONLY|O_SYNC):0;
    unsigned done=0;
    if (f)
    {
        while (done<FILM_BIN_SIZE && !lab_stopping())
        {
            int n=MIN(JS_CHUNK_BYTES,FILM_BIN_SIZE-done);
            if (FIO_ReadFile(f,io,n)!=n) break;
            memcpy(bin+done,io,n);
            done+=n;
        }
        FIO_CloseFile(f);
    }
    free(io);
    if (done!=FILM_BIN_SIZE) {free(bin);return 0;}
    return bin;
}

static void *lab_load_lut(unsigned id) {return lab_get_lut(id,0,0);}
static int lab_active(void)
{
    if (lab_stopping() || studio_film_busy || is_movie_mode() || RECORDING ||
        shooting_mode<SHOOTMODE_P || shooting_mode>SHOOTMODE_M) return 0;
    return studio_film_current_id();
}
struct lab_request {
    int id,manual;
    unsigned token,enqueued,identity,wide;
    char path[32];
};
#define LAB_QSIZE 32
static struct lab_request lab_queue[LAB_QSIZE];
static volatile unsigned lab_head,lab_tail;
static volatile int lab_running;
static int lab_abort(unsigned token);
static int lab_yield_needed(void);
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
    int s=studio_lab_state;
    if (lab_full_at && (unsigned)(get_ms_clock()-lab_full_at)<3000) return 26;
    unsigned count=(unsigned)(lab_tail-lab_head)+1;
    if (s==1) return 1;
    if (s==2) return (2+studio_lab_progress/5) | (count<<8);
    if (s<3 || (unsigned)(get_ms_clock()-lab_notice_at)>7500) return 0;
    return s==3?23:s==8?24:25|(lab_error<<8);
}
static void lab_enqueue(struct lab_request *job)
{
    unsigned now=get_ms_clock();
    unsigned flags=cli();
    if (lab_tail-lab_head < LAB_QSIZE && job->token==lab_cancel)
    {
        job->enqueued=now;
        lab_queue[lab_tail%LAB_QSIZE]=*job;
        lab_tail++;
        if (!lab_running) {studio_lab_progress=0;studio_lab_state=1;}
    }
    else if (job->token==lab_cancel) lab_full_at=now;
    sei(flags);
    lab_signal(LAB_WORK);
}
static int lab_take(struct lab_request *job)
{
    unsigned flags=cli();
    int ok=lab_head!=lab_tail;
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
#include "lab_shot.inc"

static void lab_key(unsigned id,int plus)
{
    if (!plus)
    {
        if (lab_busy())
        {
            unsigned flags=cli();
            lab_cancel++;
            lab_head=lab_tail;
            lab_shot_id=0;
            sei(flags);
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
    int state=studio_lab_state;
    if (!lab_busy() && (unsigned)(get_ms_clock()-lab_notice_at)>16000) state=0;
    if (lab_full_at && (unsigned)(get_ms_clock()-lab_full_at)<3000) return "Queue full";
    switch (state)
    {
        case 1:return lab_wait==1?"Temporary memory busy":lab_wait==2?"Reopening after menu":"Waiting for idle. Leave Live View.";
        case 2:if (lab_wait==3) return "Return to standby to finish";
               snprintf(buf,n,"%s  %d%s  [%d]",rbf_translate(lab_paused?"Paused":"Developing"),
                    studio_lab_progress,"%",1+(int)(lab_tail-lab_head));return buf;
        case 3:snprintf(buf,n,"%s  %s",rbf_translate("Saved copy"),lab_output);return buf;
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

#define LAB_BLOCK 65536
struct lab_io {
    FILE *in,*out;
    unsigned char *dma,*push;
    unsigned have,cursor,pending,capacity;
    unsigned written,token,checksum,headsum;
    unsigned *identity;
    int error,borrowed,measure;
};
static int lab_abort(unsigned token)
{
    return token!=lab_cancel || lab_stopping() || get_shooting_card()!=get_ml_card();
}
static int lab_pause(unsigned token,int commit)
{
    /* Canon owns the LCD throughout quick review and native playback.
     * Never rename the JPEG while the user is viewing it. */
    while (!lab_abort(token))
    {
        if (!lab_viewing && !lv && !lab_shooting && !LV_PAUSED && !sensor_cleaning && !RECORDING && !is_movie_mode() &&
            !lens_info.job_state && !get_halfshutter_pressed() && !is_intervalometer_running() &&
            (gui_state==GUISTATE_IDLE || (!commit && (menu_shown || PLAY_OR_QR_MODE)))) return 1;
        unsigned now=get_ms_clock();
        msleep(80);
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
    if (r>0 && io->measure)
    {
        if (write) {lab_diag.wr+=r;lab_diag.write_us+=(unsigned)get_us_clock()-start;}
        else {lab_diag.rd+=r;lab_diag.read_us+=(unsigned)get_us_clock()-start;}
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
static __attribute__((optimize("O2,unroll-loops"))) unsigned lab_sum(unsigned sum,const unsigned char *data,unsigned n)
{
    /* Keep the original per-byte FNV stream. Unroll the loop without
     * depending on alignment or unaligned ARM loads. */
    while (n>=8)
    {
        for (int k=0;k<8;k++) sum=(sum^*data++)*16777619u;
        n-=8;
    }
    while (n--) sum=(sum^*data++)*16777619u;
    return sum;
}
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
    if (!io->written && len>=1024) io->headsum=lab_sum(2166136261u,src,1024);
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
    io->dma=__mem_malloc(2*io->capacity,MEM_LAB|MEM_DMA,__FILE__,__LINE__);
    if (!io->dma) return 0;
    io->push=io->dma+io->capacity;
    io->borrowed|=2;
    return 1;
}
/* Re-open the completed, closed file. Confirm every byte, not just the
 * directory entry, before the only code that can rename a camera original. */
static int lab_check_file(struct lab_io *io,const char *name,unsigned char *cached)
{
    if (io->written<4 || !lab_sized(name,io->written)) return 0;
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
                if (!lab_pause(io->token,0) || !lab_pages(io)) break;
            }
        }
        else if (!lab_pause(io->token,0)) break;
        int n=MIN(remain,io->capacity);
        if (FIO_ReadFile(f,io->dma,n)!=n) break;
        if (remain==io->written && (io->dma[0]!=255 || io->dma[1]!=216)) break;
        if (cached) memcpy(cached,io->dma,n);
        sum=lab_sum(sum,cached?cached:io->dma,n);
        tail=((n>1?io->dma[n-2]:tail&255)<<8)|io->dma[n-1];
        remain-=n;
    }
    FIO_CloseFile(f);
    return !remain && sum==io->checksum && tail==0xffd9;
}
static int lab_destination(unsigned id,char *tmp,char *final)
{
    static unsigned last[11];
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
    unsigned char *dma=lab_dma();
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
    if (j->manual)
    {
        if (lab_exists(final)) return 7;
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
    lab_wait=3;
    if (!valid || !lab_pause(j->token,1) || !studio_lab_auto) return 7;
    lab_wait=0;
    if (lab_exists(backup)) return lab_failed(75,7);
    if (!lab_sized(j->path,size) || !lab_sized(tmp,bytes) || !lab_same_photo(j) || lab_abort(j->token) ||
        PLAY_OR_QR_MODE || gui_state!=GUISTATE_IDLE || lab_shooting || lens_info.job_state) return 7;
    FIO_RenameFile(j->path,backup);
    if (lab_exists(j->path)) return lab_failed(76,7);
    if (!lab_sized(backup,size)) return lab_failed(78,10);
    if (!lab_abort(j->token)) FIO_RenameFile(tmp,j->path);
    if (lab_sized(j->path,bytes) && !lab_exists(tmp)) return 3;
    if (!lab_exists(j->path) && !lab_stopping()) FIO_RenameFile(backup,j->path);
    return lab_sized(j->path,size)?lab_failed(77,7):lab_failed(78,10);
}

/* The JPEG module is outside ML/MODULES and loads only on the first
 * request after boot, after Canon has initialized the display and file pools. */
#include "module.h"
static struct {
    void *handle;
    void (*palette)(uint8_t *,const uint32_t *);
    void (*bitmap)(uint8_t *,const uint32_t *,const uint8_t *,unsigned);
    __typeof__(&js_preview_open) preview_open;
    __typeof__(&js_screen) screen;
    __typeof__(&film_workspace) workspace;
    __typeof__(&film_context_bytes) context;
    __typeof__(&film_resume) resume;
    __typeof__(&film_init) init;
    __typeof__(&film_row) row;
    __typeof__(&js_open) open;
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
    if (remain || hash!=LAB_CODEC_HASH) return 0;
    void *image=0;
    void *handle=studio_lab_link(path,&image,&lab_stage);
    if (!handle) return 0;
    #define BIND_JPEG(field,name) lab_jpeg.field=(__typeof__(&name))module_get_symbol(handle,#name)
    BIND_JPEG(preview_open,js_preview_open);
    BIND_JPEG(screen,js_screen);
    BIND_JPEG(workspace,film_workspace);
    BIND_JPEG(context,film_context_bytes);
    BIND_JPEG(resume,film_resume);
    BIND_JPEG(init,film_init);
    BIND_JPEG(row,film_row);
    BIND_JPEG(open,js_open);
    BIND_JPEG(read,js_read);
    BIND_JPEG(write,js_write);
    BIND_JPEG(finish,js_finish);
    BIND_JPEG(thumb,js_thumbnail);
    BIND_JPEG(get_thumb,js_thumbnail_read);
    #undef BIND_JPEG
    lab_jpeg.palette=(__typeof__(lab_jpeg.palette))module_get_symbol(handle,"pv_palette");
    lab_jpeg.bitmap=(__typeof__(lab_jpeg.bitmap))module_get_symbol(handle,"pv_bitmap");
    module_unload(handle);
    if (!lab_jpeg.palette || !lab_jpeg.bitmap || !lab_jpeg.workspace || !lab_jpeg.context || !lab_jpeg.resume || !lab_jpeg.init ||
        !lab_jpeg.row || !lab_jpeg.screen || !lab_jpeg.preview_open || !lab_jpeg.open || !lab_jpeg.read || !lab_jpeg.write ||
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
        lab_jpeg.init(work,n,bin,FILM_BIN_SIZE,id,160,120);
    unsigned in=0,out=0;
    while (ok && out<120 && in<240)
    {
        int r=lab_jpeg.row(work,in<120 ? data+480*in:0,data+480*out);
        in++;
        if (r<0) ok=0;
        else out+=r;
    }
    if (ok && out==120) {lab_stage=54;ok=lab_jpeg.thumb(arena,data,160,120,480);}
    else ok=0;
    free(data);
    free(work);
    return ok;
}
#include "cache.inc"
#define LAB_REOPEN 11
#include "pause.inc"
static int lab_develop(struct lab_request *j)
{
    uint32_t size=0,last=0;
    lab_safe=1;
    if (lab_yield_needed()) lab_discard_spare();
    if (!lab_pause(j->token,0)) return 8;
    lab_stage=51;
    if (j->manual && !j->path[0])
    {
        if (lab_exists("ML/FILM/INPUT.JPG"))
            snprintf(j->path,sizeof(j->path),"ML/FILM/INPUT.JPG");
        else if (!lab_path(j->path,0)) return 5;
    }
    for (int i=0;i<20;i++)
    {
        if (!lab_pause(j->token,0)) return 8;
        if (!FIO_GetFileSize(j->path,&size) && size>=128 && size==last) break;
        last=size;
        size=0;
        msleep(160);
    }
    if (!size || size>40u*1024*1024) return 5;
    lab_stage=71;
    struct card_info *card=get_ml_card();
    if (card->free_space_raw<=0 || card->cluster_size<=0 ||
        (uint64_t)card->free_space_raw*card->cluster_size < 72u*1024*1024) return 7;
    if (lab_abort(j->token)) return 8;
    lab_safe=0;
    lab_wait=0;
    studio_lab_progress=0;
    studio_lab_state=2;
    lab_refresh();
    char tmp[64],final[64];
    int status=6,created=0;
    j->identity=0;
    struct lab_io io={.token=j->token,.checksum=2166136261u,.identity=&j->identity,.measure=1};
    void *raw=0;
    unsigned arena_bytes=JS_ARENA_BYTES;
    struct lab_filter filter={.id=j->id};
    struct lab_cache cache={0};
    unsigned w=0,h=0,n=0;
    studio_trim_graphics();
    lab_memory();
    if (!lab_codec()) {status=lab_stage>=60?6:7;goto done;}
    if (lab_yield_needed()) {status=LAB_REOPEN;goto done;}
    lab_memory();
    lab_stage=61;
    /* A small contiguous heap can still hold the real IJG stream.
     * Oversized markers trigger one bounded retry with the original size. */
    arena_bytes=j->wide?JS_ARENA_BYTES:256u*1024u;
    if (lab_spare.raw && lab_spare.bytes==arena_bytes)
    {
        raw=lab_spare.raw;lab_spare.raw=0;
        ++lab_diag.reused;
    }
    else raw=__mem_malloc(arena_bytes+8,MEM_LAB_PIN,__FILE__,__LINE__);
    if (!raw)
    {
        arena_bytes=JS_ARENA_BYTES;
        raw=lab_alloc(arena_bytes+8);
        if (!raw) goto done;
        io.borrowed=1;
    }
    lab_stage=62;
    lab_diag.kib=arena_bytes/1024u;
    for (io.capacity=LAB_BLOCK;io.capacity>=JS_CHUNK_BYTES;io.capacity/=2)
    {
        io.dma=__mem_malloc(2*io.capacity,MEM_DMA|MEM_LAB_PIN,__FILE__,__LINE__);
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
    else filter.bin=lab_get_lut(j->id,&lab_stage,&filter.pin);
    lab_discard_spare();
    if (!filter.bin) {status=lab_stage==63?6:4;goto done;}
    if (lab_yield_needed()) {status=LAB_REOPEN;goto done;}
    void *arena=(void *)(((uintptr_t)raw+7)&~(uintptr_t)7);
    io.in=FIO_OpenFile(j->path,O_RDONLY|O_SYNC);
    status=5;
    lab_stage=51;
    if (!io.in) goto done;
    lab_stage=52;
    if (!lab_jpeg.open(arena,arena_bytes,lab_read,lab_write,&io,&w,&h)) goto done;
    n=lab_jpeg.workspace(w,h);
    if (!n || w>5184 || h>3456) goto done;
    /* For an in-place result the camera thumbnail must also be usable. */
    if (!j->manual && !lab_thumbnail(arena,filter.bin,j->id))
    {
        if (lab_stage==64) status=6;
        goto done;
    }
    status=6;
    lab_stage=65;
    filter.n=n;filter.w=w;filter.h=h;
    if (!lab_reserve(&filter)) goto done;
    status=4;
    lab_stage=42;
    if (!lab_jpeg.init(filter.work,n,filter.bin,FILM_BIN_SIZE,j->id,w,h)) goto done;
    status=7;
    lab_stage=72;
    if (!lab_destination(j->id,tmp,final) || lab_abort(j->token)) goto done;
    io.out=FIO_CreateFile(tmp);
    if (!io.out) goto done;
    created=1;
    if (!j->manual && w==5184 && h==3456) lab_cache_open(&cache,j);
    status=5;
    unsigned row=0,last_notice=0,last_yield=get_ms_clock(),last_power=last_yield;
    for (unsigned y=0;row<h && y<2*h;y++)
    {
        if (lab_abort(j->token)) goto done;
        if (lab_yield_needed())
        {
            lab_stage=79;
            unsigned pause_at=get_ms_clock(),old_wait=lab_diag.wait;
            int result=lab_yield(&filter,&io,j->token,tmp);
            lab_diag.wait=old_wait+((unsigned)get_ms_clock()-pause_at);
            if (result) {status=result;goto done;}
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
            if (cache.fp && !(row&7))
            {
                lab_cache_row(&cache,arena,rgb);
                lab_diag.cache+=(unsigned)get_us_clock()-t1;
            }
        }
        unsigned now=get_ms_clock();
        if (now-last_yield>480) {msleep(10);last_yield=now;}
        if (now-last_power>5000) {powersave_prolong();last_power=now;}
        int pct=(int)(row*99/h);
        if (studio_lab_progress!=pct && now-last_notice>350)
        {
            studio_lab_progress=pct;
            lab_refresh();
            last_notice=now;
        }
    }
    lab_stage=57;
    if (row!=h || !lab_jpeg.finish(arena) || !lab_flush(&io)) goto done;
    FIO_CloseFile(io.out);io.out=0;
    lab_cache_end(&cache,io.headsum);
    FIO_CloseFile(io.in);io.in=0;
    status=7;
    unsigned next=(lab_head!=lab_tail && !lab_yield_needed() && !j->manual);
    if (next && filter.pin && lab_queue[lab_head%LAB_QSIZE].id==j->id)
    {
        lab_spare.bin=filter.bin;filter.bin=0;lab_spare.id=j->id;
    }
    lab_release(&filter);
    if (io.borrowed&1) {free(raw);raw=arena=0;}
    unsigned milestone=get_ms_clock();
    lab_stage=73;
    lab_safe=1;
    if (!lab_check_file(&io,tmp,arena) || lab_abort(j->token)) goto done;
    if (next && raw && !lab_yield_needed())
    {
        lab_spare.raw=raw;lab_spare.bytes=arena_bytes;raw=0;
    }
    free(raw);raw=0;free(io.dma);io.dma=0;
    lab_diag.check+=(unsigned)get_ms_clock()-milestone;
    lab_stage=74;
    milestone=get_ms_clock();
    status=lab_publish(j,tmp,final,size,io.written);
    lab_diag.publish+=(unsigned)get_ms_clock()-milestone;
    if (status==3)
    {
        lab_diag.ready=cache.ready;
        if (!j->manual) lab_play_saved(j->path,io.written,io.checksum,j->id,&cache);
        snprintf(lab_output,sizeof(lab_output),"%s",j->manual?final+12:j->path+17);
        studio_lab_progress=100;
    }
done:
    if (status!=3 || lab_head==lab_tail || lab_yield_needed()) lab_discard_spare();
    if (status==6) lab_memory();
    if (status!=3) lab_cache_drop(&cache);
    if (io.in) FIO_CloseFile(io.in);
    if (io.out) FIO_CloseFile(io.out);
    if (created && status!=3 && status!=10 && !lab_stopping()) FIO_RemoveFile(tmp);
    free(io.dma);free(raw);lab_release(&filter);
    if (status==3 || status==10) return status;
    if (status==5 && !io.error && arena_bytes<JS_ARENA_BYTES &&
        lab_stage>=52 && lab_stage<=56 && !lab_abort(j->token))
    {
        j->wide=1;
        return LAB_REOPEN;
    }
    if (io.error) {lab_stage=io.error==7?70:lab_stage;status=io.error;}
    return lab_abort(j->token)?8:status;
}
static void lab_developer(void *unused)
{
    lab_listen(LAB_WORK,"film.work");
    for (;;)
    {
        if (lab_stopping() || lab_head==lab_tail)
        {
            lab_discard_spare();
            lab_wait_event(LAB_WORK,2000);
        }
        struct lab_request job;
        if (lab_stopping() || !lab_take(&job)) continue;
        memset(&lab_diag,0,sizeof(lab_diag));
        lab_diag.start=get_ms_clock();
        int result;
        for (;;)
        {
            result=lab_develop(&job);
            lab_safe=1;lab_paused=0;
            if (result==LAB_REOPEN)
            {
                lab_wait=2;
                lab_diag.reopens++;
            }
            else if (result==6 && !studio_lab_progress && lab_diag.tries<2)
            {
                lab_wait=1;
                lab_diag.tries++;
            }
            else break;
            lab_discard_spare();
            lab_status(1);
            msleep(lab_wait==1?600*lab_diag.tries:100);
            if (!lab_pause(job.token,0)) {result=8;break;}
        }
        lab_wait=0;
        if (result!=3) lab_discard_spare();
        if (result!=3 && result!=8) lab_error=lab_stage;
        if (result!=8)
            lab_record(&job,result);
        lab_running=0;
        if (result==3 && lab_head!=lab_tail) lab_status(1);
        else lab_status(result);
    }
}
TASK_CREATE("film_develop",lab_developer,0,0x1e,0x8000);
#include "play.inc"
