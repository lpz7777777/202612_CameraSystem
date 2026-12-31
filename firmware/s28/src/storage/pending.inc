/* SPDX-License-Identifier: GPL-2.0-or-later
 * S28. Watcher owns discovery. The worker alone writes JPEG receipts.
 * No DCIM inventory scan, recreation of missing photos or reuse of TMP.
 * Every on-card record is little endian. The final word seals all prior
 * bytes. V1 (80 bytes) shares the first 76 bytes with V2 (100 bytes). */
#include "lab_codec.h"
#define Q_SLOTS 64
#define Q_MAGIC 0x31514c53u
#define Q_V1_BYTES 80u
struct q_entry {
    unsigned magic,version,slot,id,mode,size,head,raw_size,raw_head;
    char path[32];
    unsigned jpg_bytes,jpg_sum;
    unsigned sequence,recipe,engine,source_sample,raw_sample,seal;
};
typedef char q_record_size_check[sizeof(struct q_entry)==100 ? 1 : -1];
static unsigned q_issued[2],q_cursor,q_scan,q_cancelled,q_retry,q_sequence;
static unsigned q_generation[Q_SLOTS];
/* Retry state is intentionally volatile across boots. A slot is reusable
 * only after both records are gone. Defer never retries an entire JPEG. */
static struct q_state {
    volatile unsigned due;
    unsigned char tries,review;
} q_states[Q_SLOTS];
static unsigned lab_sum(unsigned,const unsigned char *,unsigned);
static unsigned q_recipe(unsigned id)
{
    /* FNV-1a of the complete 215686-byte S21..S28 recipe payloads.
     * test_storage.py checks this table against all ten source assets. */
    static const unsigned hash[]={0,344858026u,4005983719u,111439903u,
        81606413u,1320897217u,3352337772u,2605092968u,2716427182u,
        3168817225u,1033100641u};
    return id>=1 && id<=10 ? hash[id] : 0;
}
static int q_lut_ok(const struct lab_request *j,const void *bin)
{
    unsigned recipe=q_recipe(j->id);
    return bin && recipe && (j->manual || j->recipe==recipe) &&
           lab_lut_sum(bin)==recipe;
}
static void q_mark_review(unsigned slot)
{
    if (!slot || slot>Q_SLOTS) return;
    unsigned flags=cli();
    struct q_state *s=q_states+slot-1;
    if (!s->review) {s->review=1;++q_review;}
    s->due=0;
    sei(flags);
}
static void q_reset_slot(unsigned slot)
{
    struct q_state *s=q_states+slot-1;
    unsigned flags=cli();
    if (s->review && q_review) --q_review;
    *s=(struct q_state){0};
    sei(flags);
}
static unsigned q_size(unsigned version) {return version==1?Q_V1_BYTES:sizeof(struct q_entry);}
static unsigned q_hash(const struct q_entry *r)
{
    return lab_sum(2166136261u,(const unsigned char *)r,q_size(r->version)-4);
}
static void q_name(char *p,unsigned slot,int receipt)
{
    snprintf(p,32,"ML/FILM/Q%07d.%s",slot,receipt?"JOK":"PND");
}
static int q_allowed(void)
{
    return !lab_stopping() && get_ml_card() && get_shooting_card()==get_ml_card();
}
static int q_safe_path(const char *p)
{
    struct card_info *card=get_ml_card();
    if (!card || !card->drive_letter || p[0]!=card->drive_letter[0] || memcmp(p+1,":/DCIM/",7) ||
        p[8]<'1' || p[8]>'9' || p[16]!='/' || memcmp(p+25,".JPG",5)) return 0;
    for (int i=8;i<25;i++)
    {
        if (i==16) continue;
        if (p[i]>='0' && p[i]<='9') continue;
        if (i<11 || i>=21 || (p[i]!='_' && (p[i]<'A' || p[i]>'Z'))) return 0;
    }
    return memcmp(p+21,"0000",4)!=0;
}
static int q_read(unsigned slot,int receipt,struct q_entry *r,unsigned char *buf)
{
    char name[32];q_name(name,slot,receipt);
    uint32_t bytes=0;
    if (!slot || slot>Q_SLOTS || !q_allowed() || FIO_GetFileSize(name,&bytes) ||
        (bytes!=sizeof(*r) && bytes!=Q_V1_BYTES) || !q_allowed()) return 0;
    FILE *f=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (!f) return 0;
    int got=q_allowed()?FIO_ReadFile(f,buf,bytes):-1;
    FIO_CloseFile(f);
    if (got!=(int)bytes || !q_allowed()) return 0;
    memset(r,0,sizeof(*r));
    memcpy(r,buf,bytes-4);
    memcpy(&r->seal,buf+bytes-4,4);
    if (r->magic!=Q_MAGIC || (r->version!=1 && r->version!=2) ||
        q_size(r->version)!=bytes || r->slot!=slot || r->id<1 || r->id>10 ||
        r->mode>2 || r->size<1024 || r->size>40u*1024*1024 || !r->head ||
        !q_safe_path(r->path) || r->path[30] || r->path[31] ||
        q_hash(r)!=r->seal) return 0;
    /* A V1 RAW ticket without a usable identity must not acquire a later
     * file which happens to have the same name. */
    if (r->mode==1)
    {
        if (r->raw_size<4096 || r->raw_size>64u*1024*1024 || !r->raw_head) return 0;
    }
    else if (r->raw_size || r->raw_head || r->raw_sample) return 0;
    if (r->version==1)
    {
        r->recipe=q_recipe(r->id);
        r->engine=1792521986u;  /* Only the S21/S22 reference codec. */
    }
    else if (!r->sequence) return 0;
    /* Pairs from the byte-identical S21-S26 reference decoders are
     * eligible for recovery. Keep their original record checksum intact. */
    if ((r->engine!=LAB_CODEC_HASH && r->engine!=3415231599u && r->engine!=2045166842u && r->engine!=167409924u && r->engine!=1792521986u) ||
        r->recipe!=q_recipe(r->id)) return 0;
    return receipt ? (r->jpg_bytes>=1024 && r->jpg_bytes<=40u*1024*1024)
                   : (!r->jpg_bytes && !r->jpg_sum);
}
static int q_create(struct q_entry *r,int receipt,unsigned char *buf)
{
    char name[32];q_name(name,r->slot,receipt);
    if (!q_allowed()) return 0;
    FILE *f=lab_create_new(name);
    if (!f) return 0;
    unsigned bytes=q_size(r->version);
    r->seal=q_hash(r);
    memcpy(buf,r,bytes-4);
    memcpy(buf+bytes-4,&r->seal,4);
    int n=q_allowed()?FIO_WriteFile(f,buf,bytes):-1;
    FIO_CloseFile(f);
    struct q_entry after;
    return n==(int)bytes && q_read(r->slot,receipt,&after,buf) && !memcmp(r,&after,sizeof(*r));
}
static int q_identify(const char *path,unsigned char *buf,int raw,unsigned *len,
                      unsigned *sig,unsigned *sample)
{
    uint32_t size=0;
    unsigned n=raw?4096:1024;
    if (!q_allowed() || FIO_GetFileSize(path,&size) || size<n ||
        size>(raw?64u:40u)*1024*1024 || !q_allowed()) return 0;
    FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    if (!f) return 0;
    int ok=q_allowed() && FIO_ReadFile(f,buf,n)==(int)n &&
           (raw || (buf[0]==255 && buf[1]==216));
    unsigned head=ok?lab_sum(2166136261u,buf,n):0;
    if (ok && sample)
    {
        unsigned sum=2166136261u;
        for (unsigned k=0;k<2;k++)
        {
            unsigned offset=k?size-512:((size/2)&~511u);
            if (!q_allowed() || FIO_SeekSkipFile(f,offset,SEEK_SET)!=offset ||
                !q_allowed() || FIO_ReadFile(f,buf,512)!=512) {ok=0;break;}
            sum=lab_sum(sum,buf,512);
        }
        *sample=sum;
    }
    FIO_CloseFile(f);
    if (!ok || !head || !q_allowed() || !lab_sized(path,size)) return 0;
    *len=size;*sig=head;
    return 1;
}
static int q_matches(const struct lab_request *j,const struct q_entry *r)
{
    /* Require the receipt to identify exactly the original PND,
     * including the engine version even across a compatible upgrade. */
    struct q_entry source=*r;
    source.jpg_bytes=source.jpg_sum=0;
    return q_hash(&source)==j->seal && r->version==j->ticket_version && r->slot==j->slot && r->id==(unsigned)j->id &&
           r->mode==j->cr_mode && !strcmp(j->path,r->path) &&
           r->size==j->source_bytes && r->head==j->source_id &&
           r->raw_size==j->raw_bytes && r->raw_head==j->raw_id &&
           r->sequence==j->sequence && r->recipe==j->recipe &&
           r->source_sample==j->source_sample && r->raw_sample==j->raw_sample;
}
static void q_bind(struct lab_request *j,const struct q_entry *r)
{
    memcpy(j->path,r->path,30);
    j->slot=r->slot;j->id=r->id;j->cr_mode=r->mode;
    j->source_bytes=r->size;j->source_id=r->head;
    j->raw_bytes=r->raw_size;j->raw_id=r->raw_head;
    j->seal=r->seal;j->ticket_version=r->version;j->sequence=r->sequence;j->recipe=r->recipe;
    j->source_sample=r->source_sample;j->raw_sample=r->raw_sample;
}
static unsigned char *q_buffer(void)
{
    return studio_rt_alloc(ST_RT_LAB,4096,MEM_DMA|MEM_LAB_PIN);
}
static int q_same(const struct lab_request *j,const char *path,int raw,unsigned char *buf)
{
    unsigned n=0,head=0,sample=0;
    return q_identify(path,buf,raw,&n,&head,j->ticket_version==2?&sample:0) &&
           n==(raw?j->raw_bytes:j->source_bytes) && head==(raw?j->raw_id:j->source_id) &&
           sample==(raw?j->raw_sample:j->source_sample);
}
static int q_source_ok(const struct lab_request *j,int raw)
{
    if (j->manual) return !raw;
    if (!j->slot || !q_allowed() || j->token!=lab_cancel || (raw && j->cr_mode!=1)) return 0;
    char path[32];
    memcpy(path,j->path,30);
    if (raw) memcpy(path+25,".CR2",5);
    unsigned char *buf=q_buffer();
    int ok=buf && q_same(j,path,raw,buf);
    free(buf);
    return ok;
}
static void q_capture(struct lab_request *j)
{
    if (!q_allowed() || !q_safe_path(j->path) || !q_recipe(j->id) ||
        lab_tail-lab_head>=LAB_QSIZE) {++q_skipped;return;}
    unsigned char *buf=q_buffer();
    if (!buf) {++q_skipped;return;}
    struct q_entry r={.magic=Q_MAGIC,.version=2,.id=j->id,.mode=j->cr_mode,
                      .recipe=q_recipe(j->id),.engine=LAB_CODEC_HASH};
    memcpy(r.path,j->path,30);
    if (!q_identify(r.path,buf,0,&r.size,&r.head,&r.source_sample)) goto out;
    if (r.mode==1)
    {
        char raw[32];memcpy(raw,r.path,30);memcpy(raw+25,".CR2",5);
        uint32_t size=0;
        if (!q_allowed()) goto out;
        if (FIO_GetFileSize(raw,&size) || size<4096) r.mode=2;
        else if (!q_identify(raw,buf,1,&r.raw_size,&r.raw_head,&r.raw_sample)) goto out;
    }
    /* Monotonic within this boot. Identity across boots additionally
     * includes both source signatures, folder, path, recipe and codec. */
    if (!q_sequence) q_sequence=get_ms_clock();
    if (!++q_sequence) ++q_sequence;
    r.sequence=q_sequence;
    for (int i=0;i<Q_SLOTS && q_allowed() && j->token==lab_cancel;i++)
    {
        char name[32];
        r.slot=1+(q_cursor++%Q_SLOTS);
        q_name(name,r.slot,0);if (lab_exists(name)) continue;
        q_name(name,r.slot,1);if (lab_exists(name)) continue;
        if (q_create(&r,0,buf))
        {
            q_reset_slot(r.slot);
            q_bind(j,&r);
            q_generation[r.slot-1]=j->token;
            q_issued[(r.slot-1)/32]|=1u<<((r.slot-1)%32);
        }
        else if (q_allowed()) q_mark_review(r.slot);
        break;
    }
out:
    if (!j->slot) ++q_skipped;
    free(buf);
}
static int q_receipt(struct lab_request *j,unsigned bytes,unsigned sum)
{
    if (j->manual) return 1;
    if (!j->slot || !q_allowed() || j->token!=lab_cancel) return 0;
    unsigned char *buf=q_buffer();
    struct q_entry r;
    int valid=buf && q_read(j->slot,0,&r,buf) && q_matches(j,&r);
    if (valid)
    {
        char name[32];q_name(name,j->slot,1);
        if (lab_exists(name))
        {
            struct q_entry old;
            valid=q_read(j->slot,1,&old,buf) && q_matches(j,&old) &&
                  old.jpg_bytes==bytes && old.jpg_sum==sum;
        }
        else { r.jpg_bytes=bytes;r.jpg_sum=sum;valid=q_create(&r,1,buf); }
    }
    free(buf);
    return valid;
}
static void q_retire(struct lab_request *j)
{
    if (!j->slot || !q_allowed()) return;
    struct q_entry r;
    unsigned char *buf=q_buffer();
    if (!buf) return;
    if (q_read(j->slot,0,&r,buf) && q_matches(j,&r))
    {
        char name[32];q_name(name,j->slot,1);
        if (lab_exists(name))
        {
            if (!q_read(j->slot,1,&r,buf) || !q_matches(j,&r) ||
                (j->ready_bytes && (r.jpg_bytes!=j->ready_bytes || r.jpg_sum!=j->ready_sum)))
                goto conflict;
            if (!q_allowed()) goto out;
            FIO_RemoveFile(name);
        }
        if (!q_allowed()) goto out;
        if (!lab_vacant(name)) goto conflict;
        if (!q_allowed()) goto out;
        q_reset_slot(j->slot);
        q_name(name,j->slot,0);FIO_RemoveFile(name);
        goto out;
    }
conflict:
    if (q_allowed()) q_mark_review(j->slot);
out:
    free(buf);
}

/* Only the worker schedules retries after publishing the JPEG. The
 * watcher later rebuilds the request from both records and both sources.
 * One failed job never holds the worker while its delay is running. */
static int q_defer(const struct lab_request *j)
{
    if (!j->slot || j->slot>Q_SLOTS || j->manual || j->cr_mode!=1 ||
        j->restart>=3 || !q_allowed()) return 0;
    struct q_state *s=q_states+j->slot-1;
    unsigned now=get_ms_clock(),flags=cli();
    int ok=j->token==lab_cancel && !s->review && !s->due && s->tries<2;
    if (ok)
    {
        unsigned due=now+(s->tries?8000u:2000u);
        ++s->tries;
        s->due=due?due:1;
    }
    sei(flags);
    return ok;
}

/* Run only on the watcher. A backup alone cannot establish completion.
 * A JPEG receipt plus an original already in BACKUP allows RAW-only work.
 * A potentially complete pair goes through a separate, read-only check
 * on the worker. Missing DCIM entries are never reconstructed. */
static int q_restore_job(unsigned slot,int cancel,unsigned expected,int raw_only)
{
    char name[64],raw[32];
    q_name(name,slot,0);
    if (!lab_exists(name))
    {
        /* A deferred job is known to have had a matching PND at the
         * previous JPEG commit. Never rediscover it from a bare JOK. */
        if (q_states[slot-1].tries && q_allowed()) q_mark_review(slot);
        return 0;
    }
    unsigned char *buf=q_buffer();
    if (!buf) {q_retry=1;return 0;}
    int queued=0;
    struct q_entry r;
    struct lab_request j={.token=lab_cancel,.restart=1};
    if (!q_read(slot,0,&r,buf)) goto conflict;
    if (expected && (expected!=r.seal || !q_states[slot-1].review)) goto out;
    q_bind(&j,&r);
    if (cancel && q_states[slot-1].review) goto out;
    q_name(name,slot,1);
    struct q_entry receipt;
    int has_receipt=lab_exists(name);
    if (has_receipt && (!q_read(slot,1,&receipt,buf) || !q_matches(&j,&receipt))) goto conflict;
    snprintf(name,sizeof(name),"ML/FILM/BACKUP/%s",j.path+8);
    if (lab_exists(name))
    {
        if (!has_receipt || !q_same(&j,name,0,buf) ||
            !lab_sized(j.path,receipt.jpg_bytes)) goto conflict;
        j.ready_bytes=receipt.jpg_bytes;j.ready_sum=receipt.jpg_sum;
        if (j.cr_mode!=1) j.restart=3;
    }
    /* The backup directory itself may not yet exist for the first shot.
     * Only a matching original can restart. The worker must separately
     * prove vacancy under the real backup directory before committing. */
    else if (q_states[slot-1].tries || !q_same(&j,j.path,0,buf)) goto conflict;
    if (j.cr_mode==1)
    {
        memcpy(raw,j.path,30);memcpy(raw+25,".CR2",5);
        memcpy(name+32,".CR2",5);
        if (lab_exists(name))
        {
            uint32_t size=0;
            if (!j.ready_bytes || !q_same(&j,name,1,buf) || !q_allowed() ||
                FIO_GetFileSize(raw,&size) || size<2u*1024*1024 || size>104u*1024*1024)
                goto conflict;
            j.restart=4;
        }
        else if (!q_same(&j,raw,1,buf)) goto conflict;
        if (j.ready_bytes && !studio_lab_raw && !cancel) goto out;
    }
    /* Manual retries are strictly stage-specific. Never take a second
     * pass at a published JPEG, even if its backup disappeared. */
    if (expected && (j.restart>=3 || !!j.ready_bytes!=raw_only || has_receipt!=raw_only))
        goto conflict;
    if (cancel)
    {
        /* Validate both names even if a cancellation came before the
         * first boot scan. Never erase evidence of a torn rename. */
        q_retire(&j);
        q_name(name,slot,0);
        if (q_allowed() && lab_exists(name) && !q_states[slot-1].review)
            q_retry=1;
        goto out;
    }
    if (q_allowed() && j.token==lab_cancel && j.token==q_cancelled && studio_lab_auto)
    {
        q_generation[slot-1]=j.token;
        if (expected)
        {
            if (!lab_queue || lab_tail-lab_head>=LAB_QSIZE || !rt_can_develop(1)) goto out;
            q_reset_slot(slot);
        }
        lab_enqueue(&j);
        queued=1;
    }
    goto out;
conflict:
    if (q_allowed()) q_mark_review(slot);
out:
    free(buf);
    return queued;
}
static void q_restore(unsigned slot,int cancel)
{
    q_restore_job(slot,cancel,0,0);
}
static void q_poll(void)
{
    if (q_cancelled!=lab_cancel)
    {
        if (lab_running) return;
        unsigned token=lab_cancel;
        for (unsigned i=0;i<Q_SLOTS;i++)
        {
            if (token!=lab_cancel || !q_allowed() || lab_running || !rt_can_develop(1)) return;
            q_retry=0;
            if (q_generation[i]!=token)
            {
                q_states[i].due=0;
                q_restore(i+1,1);
            }
            if (q_retry) return;
        }
        q_cancelled=token;
        q_scan=Q_SLOTS;
    }
    if (!studio_lab_auto || !q_allowed() || lab_tail-lab_head>=LAB_QSIZE) return;
    unsigned now=get_ms_clock();
    for (unsigned i=0;i<Q_SLOTS;i++)
    {
        unsigned when=q_states[i].due;
        if (!when || (int)(now-when)<0 || q_cancelled!=lab_cancel ||
            !rt_can_develop(1)) continue;
        q_states[i].due=0;
        q_retry=0;
        q_restore(i+1,0);
        if (q_retry) q_states[i].due=(now+500u)?now+500u:1;
        return;
    }
    if (q_scan>=Q_SLOTS || now<6000u) return;
    for (int step=0;step<4 && q_cancelled==lab_cancel && q_scan<Q_SLOTS && lab_tail-lab_head<LAB_QSIZE &&
         q_allowed() && rt_can_develop(1);step++)
    {
        unsigned ix=q_scan++;
        q_retry=0;
        if (!(q_issued[ix/32]&(1u<<(ix%32)))) q_restore(ix+1,0);
        if (q_retry) {q_scan=ix;return;}
    }
}
