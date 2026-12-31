/* SPDX-License-Identifier: GPL-2.0-or-later
 * S21: only lab_watch creates requests. Never infer new photos from DCIM.
 * Commit receipts are separate to avoid tearing the capture record. */
#define Q_SLOTS 64
#define Q_MAGIC 0x31514c53u
struct q_entry {
    unsigned magic,version,slot,id,mode,size,head,raw_size,raw_head;
    char path[32];
    unsigned jpg_bytes,jpg_sum,seal;
};
static unsigned q_issued[2],q_cursor,q_scan,q_cancelled,q_retry;
static volatile unsigned q_skipped;
static unsigned q_generation[Q_SLOTS];
static unsigned lab_sum(unsigned,const unsigned char *,unsigned);
static unsigned q_hash(const struct q_entry *r)
{
    return lab_sum(2166136261u,(const unsigned char *)r,sizeof(*r)-sizeof(r->seal));
}
static void q_name(char *p,unsigned slot,int receipt)
{
    snprintf(p,32,"ML/FILM/Q%07d.%s",slot,receipt?"JOK":"PND");
}
static int q_allowed(void)
{
    return !lab_stopping() && get_shooting_card()==get_ml_card();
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
    if (!q_allowed() || !lab_sized(name,sizeof(*r))) return 0;
    FILE *f=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (!f) return 0;
    int n=q_allowed()?FIO_ReadFile(f,buf,sizeof(*r)):-1;
    FIO_CloseFile(f);
    if (n!=sizeof(*r)) return 0;
    memcpy(r,buf,sizeof(*r));
    return r->magic==Q_MAGIC && r->version==1 && r->slot==slot &&
           r->id>0 && r->id<=10 && r->mode<=2 && r->size>=1024 &&
           r->size<=40u*1024*1024 && r->head && q_safe_path(r->path) &&
           q_hash(r)==r->seal && (receipt ? (r->jpg_bytes>=1024 &&
           r->jpg_bytes<=40u*1024*1024) : !r->jpg_bytes && !r->jpg_sum);
}
static int q_create(struct q_entry *r,int receipt,unsigned char *buf)
{
    char name[32];q_name(name,r->slot,receipt);
    if (!q_allowed() || lab_exists(name) || !q_allowed()) return 0;
    FILE *f=FIO_CreateFile(name);
    if (!f) return 0;
    r->seal=q_hash(r);
    memcpy(buf,r,sizeof(*r));
    int n=q_allowed()?FIO_WriteFile(f,buf,sizeof(*r)):-1;
    FIO_CloseFile(f);
    struct q_entry after;
    return n==sizeof(*r) && q_read(r->slot,receipt,&after,buf) && !memcmp(r,&after,sizeof(*r));
}
static int q_identify(const char *path,unsigned char *buf,unsigned n,unsigned *len,unsigned *sig)
{
    uint32_t size=0;
    if (!q_allowed() || FIO_GetFileSize(path,&size) || size<n) return 0;
    FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    if (!f) return 0;
    int got=q_allowed()?FIO_ReadFile(f,buf,n):-1;
    FIO_CloseFile(f);
    if (got!=(int)n) return 0;
    *len=size;
    *sig=lab_sum(2166136261u,buf,n);
    return *sig!=0;
}
static int q_matches(const struct lab_request *j,const struct q_entry *r)
{
    return r->slot==j->slot && r->id==(unsigned)j->id && !strcmp(j->path,r->path) &&
           r->size==j->source_bytes && r->head==j->source_id;
}
static unsigned char *q_buffer(void)
{
    return studio_rt_alloc(ST_RT_LAB,4096,MEM_DMA|MEM_LAB_PIN);
}
static void q_capture(struct lab_request *j)
{
    if (!q_allowed() || !q_safe_path(j->path) || lab_tail-lab_head>=LAB_QSIZE) return;
    unsigned char *buf=q_buffer();
    if (!buf) {++q_skipped;return;}
    struct q_entry r={.magic=Q_MAGIC,.version=1,.id=j->id,.mode=j->cr_mode};
    memcpy(r.path,j->path,30);
    if (!q_identify(r.path,buf,1024,&r.size,&r.head) || buf[0]!=255 || buf[1]!=216) goto out;
    if (r.mode==1)
    {
        char path[32];memcpy(path,r.path,30);memcpy(path+25,".CR2",5);
        q_identify(path,buf,4096,&r.raw_size,&r.raw_head);
    }
    for (int i=0;i<Q_SLOTS && q_allowed() && j->token==lab_cancel;i++)
    {
        char name[32];
        r.slot=1+(q_cursor++%Q_SLOTS);
        q_name(name,r.slot,0);if (lab_exists(name)) continue;
        q_name(name,r.slot,1);if (lab_exists(name)) continue;
        if (q_create(&r,0,buf))
        {
            j->slot=r.slot;j->source_id=r.head;j->source_bytes=r.size;
            q_generation[r.slot-1]=j->token;
            q_issued[(r.slot-1)/32]|=1u<<((r.slot-1)%32);
        }
        break;
    }
out:
    if (!j->slot) ++q_skipped;
    free(buf);
}
static int q_receipt(struct lab_request *j,unsigned bytes,unsigned sum)
{
    if (!j->slot || j->manual) return 1;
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
        char name[32];
        if (q_read(j->slot,1,&r,buf) && q_matches(j,&r) && q_allowed())
        {
            q_name(name,j->slot,1);FIO_RemoveFile(name);
        }
        if (q_allowed()) {q_name(name,j->slot,0);FIO_RemoveFile(name);}
    }
    free(buf);
}
/* Called only by the watcher in stills standby, after Canon starts.
 * Bind to exact header, size and known backup state, never to just a number.
 * A lost pair, missing DCIM name or unknown receipt cannot restore a photo. */
static void q_restore(unsigned slot,int cancel)
{
    char name[64],raw[32];
    q_name(name,slot,0);
    if (!lab_sized(name,sizeof(struct q_entry))) return;
    unsigned char *buf=q_buffer();
    if (!buf) {q_retry=1;return;}
    struct q_entry r;
    struct lab_request j={.token=lab_cancel,.restart=1};
    if (!q_read(slot,0,&r,buf)) goto out;
    memcpy(j.path,r.path,30);j.slot=slot;j.id=r.id;j.cr_mode=r.mode;
    j.source_bytes=r.size;j.source_id=r.head;
    if (cancel)
    {
        q_retire(&j);
        if (q_allowed() && lab_exists(name)) q_retry=1;
        goto out;
    }
    snprintf(name,sizeof(name),"ML/FILM/BACKUP/%s",j.path+8);
    unsigned n=0,head=0;
    if (lab_exists(name))
    {
        struct q_entry receipt;
        if (!q_read(slot,1,&receipt,buf) || !q_matches(&j,&receipt) ||
            !q_identify(name,buf,1024,&n,&head) || n!=r.size || head!=r.head ||
            !lab_sized(j.path,receipt.jpg_bytes)) goto out;
        if (r.mode!=1 || !studio_lab_raw) {q_retire(&j);goto out;}
        memcpy(name+32,".CR2",5);
        if (lab_exists(name)) {q_retire(&j);goto out;}
        j.ready_bytes=receipt.jpg_bytes;j.ready_sum=receipt.jpg_sum;
    }
    else if (!q_identify(j.path,buf,1024,&n,&head) || n!=r.size || head!=r.head) goto out;
    if (j.cr_mode==1)
    {
        memcpy(raw,j.path,30);memcpy(raw+25,".CR2",5);
        if (!r.raw_size || !r.raw_head || !q_identify(raw,buf,4096,&n,&head) ||
            n!=r.raw_size || head!=r.raw_head)
        {
            if (j.ready_bytes) goto out;
            j.cr_mode=2;
        }
    }
    if (q_allowed() && j.token==lab_cancel && j.token==q_cancelled && studio_lab_auto) lab_enqueue(&j);
out:
    free(buf);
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
            if (q_generation[i]!=token) q_restore(i+1,1);
            if (q_retry) return;
        }
        q_cancelled=token;
        q_scan=Q_SLOTS;
    }
    if (!studio_lab_auto || q_scan>=Q_SLOTS || (unsigned)get_ms_clock()<6000u) return;
    for (int step=0;step<4 && q_cancelled==lab_cancel && q_scan<Q_SLOTS && lab_tail-lab_head<LAB_QSIZE &&
         q_allowed() && rt_can_develop(1);step++)
    {
        unsigned ix=q_scan++;
        q_retry=0;
        if (!(q_issued[ix/32]&(1u<<(ix%32)))) q_restore(ix+1,0);
        if (q_retry) {q_scan=ix;return;}
    }
}
