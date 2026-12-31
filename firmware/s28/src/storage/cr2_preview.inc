/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D.115. Included only in the Studio developer, after JPEG publication.
 * Never open a camera original for writing. Work on a new OUT file, verify
 * against both sources, and preserve the original container in BACKUP.
 */
#include "cr2_layout.h"

enum cr_result {
    CR_NONE, CR_SAVED, CR_INELIGIBLE, CR_LAYOUT, CR_COLLISION, CR_MEMORY,
    CR_SPACE, CR_IO, CR_VERIFY, CR_CHANGED, CR_MOVE, CR_RESTORED, CR_RECOVER
};

#define CR_PAGES 8u
struct cr_job {
    struct lab_request *shot;
    const char *path;
    char backup[48],tmp[48];
    unsigned char *a,*b;
    uint32_t bytes;
    unsigned cap,jpg_bytes,jpg_hash,raw_head,jpg_head;
    unsigned start,skip,length,rgb,new_rgb,total;
    struct cr_layout layout;
    int created,split;
    unsigned pages;
    unsigned char *page[CR_PAGES];
};

static int cr_at(FILE *f, unsigned offset, unsigned char *dma, unsigned len)
{
    return FIO_SeekSkipFile(f,offset,SEEK_SET)==offset &&
           FIO_ReadFile(f,dma,len)==(int)len;
}

static int cr_eoi(FILE *f,unsigned end,unsigned char *dma)
{
    return end>=512 && cr_at(f,end-512,dma,512) && dma[510]==255 && dma[511]==217;
}

/* Keep all JPEG coding segments, entropy data and EOI. Remove only the
 * leading APP segments. Require the actual Studio 4:2:2 frame and SOS. */
static unsigned cr_scan(FILE *f,unsigned bytes,unsigned char *dma)
{
    static const unsigned char frame[]={
        0xff,0xc0,0,17,8,0x0d,0x80,0x14,0x40,3,1,0x21,0,2,0x11,1,3,0x11,1
    };
    unsigned pos=2;
    for (int i=0;i<8;i++)
    {
        if (pos>262144 || pos+1024>bytes || !cr_at(f,pos,dma,1024) || dma[0]!=255)
            return 0;
        if (dma[1]<0xe0 || dma[1]>0xef) break;
        unsigned n=256u*dma[2]+dma[3];
        if (n<2) return 0;
        pos+=n+2;
    }
    if (dma[1]!=0xdb) return 0;
    unsigned seen=0;
    for (unsigned i=0;i+20<=1024;)
    {
        if (dma[i]!=255) return 0;
        unsigned mark=dma[i+1],len=256u*dma[i+2]+dma[i+3];
        if (len<2 || i+2+len>1024) return 0;
        if (mark==0xda) return seen && len==12 ? pos : 0;
        if (mark==0xc0)
        {
            if (seen || memcmp(dma+i,frame,sizeof(frame))) return 0;
            seen=1;
        }
        else if (mark!=0xdb && mark!=0xc4) return 0;
        i+=len+2;
    }
    return 0;
}

static unsigned cr_hash(const unsigned char *p)
{
    return lab_sum(2166136261u,p,4096);
}

static int cr_prepare(struct cr_job *c)
{
    FILE *raw=FIO_OpenFile(c->path,O_RDONLY|O_SYNC);
    FILE *jpg=FIO_OpenFile(c->shot->path,O_RDONLY|O_SYNC);
    unsigned char *a=c->a,*b=c->b;
    struct cr_layout *l=&c->layout;
    int result=CR_IO;
    if (!raw || !jpg || !cr_at(raw,0,a,4096) || !cr_at(jpg,0,b,4096)) goto done;
    result=CR_LAYOUT;
    if (!cr_pair_matches(a,4096,b,4096)) goto done;
    c->raw_head=cr_hash(a);
    c->jpg_head=cr_hash(b);
    if (!cr_at(raw,69632,b,4096) || !cr_parse_split(a,4096,b,4096,c->bytes,l) ||
        !cr_at(raw,l->raw_pos,b,512) || !cr_raw_sof(b,512) ||
        !cr_eoi(raw,c->bytes,b) ||
        !cr_at(raw,l->old_pos,b,512) || !cr_preview_sof(b,512) ||
        !cr_eoi(raw,l->old_pos+l->old_len,b) ||
        !cr_eoi(jpg,c->jpg_bytes,b)) goto done;
    c->skip=cr_scan(jpg,c->jpg_bytes,b);
    if (!c->skip || c->skip>=c->jpg_bytes-1024) goto done;
    c->start=l->old_pos;
    c->length=c->jpg_bytes-c->skip+2;
    c->rgb=l->raw_pos-1746360u;
    c->new_rgb=(c->start+c->length+3u)&~3u;
    c->total=c->new_rgb+(c->bytes-c->rgb);
    result=CR_NONE;
done:
    if (raw) FIO_CloseFile(raw);
    if (jpg) FIO_CloseFile(jpg);
    return result;
}

static int cr_running(struct cr_job *c)
{
    return !lab_abort(c->shot->token) && studio_lab_auto && studio_lab_raw;
}

/* The pair is mandatory. Prefer its original single allocation. On a
 * fragmented heap, two independent, equally sized DMA pages can preserve
 * the requested cap even when no contiguous pair would fit. */
static int cr_pair(struct cr_job *c,unsigned limit)
{
    for (c->cap=limit;c->cap>=8192u;c->cap/=2)
    {
        unsigned n=c->cap;
#ifdef S28_CR_TRACE
        int region=studio_lab_max_region();
        if (region<=(int)n+2048) continue;
        if (region>(int)(2*n)+2048)
#endif
            c->a=studio_rt_alloc(ST_RT_LAB,2*n,MEM_DMA|MEM_LAB_PIN);
        if (c->a) c->b=c->a+n;
#ifdef S28_CR_TRACE
        else
        {
            c->a=studio_rt_alloc(ST_RT_LAB,n,MEM_DMA|MEM_LAB_PIN);
            if (!c->a) continue;
            c->b=studio_rt_alloc(ST_RT_LAB,n,MEM_DMA|MEM_LAB_PIN);
            if (!c->b) {free(c->a);c->a=0;continue;}
            c->split=1;
        }
#endif
        if (!c->a) continue;
        c->page[0]=c->a;c->page[1]=c->b;c->pages=2;
        lab_diag.cr_chunk=n;
        return 1;
    }
    return 0;
}

static void cr_trim(struct cr_job *c)
{
    while (c->pages>2) free(c->page[--c->pages]);
}

static void cr_drop(struct cr_job *c)
{
    cr_trim(c);
    if (c->split) free(c->b);
    free(c->a);
}

/* Keep extra headroom above the pinned allocator's own hard reserve.
 * Never displace a warm JPEG stream for speculative reads. */
static void cr_expand(struct cr_job *c)
{
#ifdef S28_CR_TRACE
    unsigned n=c->cap;
    while (c->pages<CR_PAGES && cr_running(c) && !job_user_pause &&
           rt_can_develop(0) && GetFreeMemForAllocateMemory()>(int)n+1536*1024+4096 &&
           studio_lab_max_region()>(int)n+2048)
    {
        unsigned char *page=studio_rt_alloc(ST_RT_LAB,n,MEM_DMA|MEM_LAB_PIN);
        if (!page) break;
        c->page[c->pages++]=page;
    }
    lab_diag.cr_batch=c->pages;
#else
    (void)c;
#endif
}

#include "stream.inc"

static int cr_same(struct cr_job *c,const char *path,unsigned bytes,unsigned hash)
{
    if (!lab_sized(path,bytes)) return 0;
    FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    if (!f) return 0;
    int same=FIO_ReadFile(f,c->a,4096)==4096 && cr_hash(c->a)==hash;
    FIO_CloseFile(f);
    return same;
}

static int cr_commit(struct cr_job *c)
{
    for (;;)
    {
        lab_wait=3;
        if (!lab_pause(c->shot->token,1) || !cr_running(c)) return CR_CHANGED;
        lab_wait=0;
        if (!lab_vacant(c->backup)) return CR_COLLISION;
        int same=lab_sized(c->tmp,c->total) &&
            cr_same(c,c->shot->path,c->jpg_bytes,c->jpg_head) &&
            cr_same(c,c->path,c->bytes,c->raw_head) && q_source_ok(c->shot,1);
        if (!cr_running(c)) return CR_CHANGED;
        if (!rt_can_develop(1)) continue;
        if (!same) return CR_CHANGED;
        break;
    }
    /* There is no atomic pair rename on FAT. No waits, opens or user
     * callbacks in the gap. Never delete or overwrite an existing backup. */
    FIO_RenameFile(c->path,c->backup);
    if (lab_exists(c->path)) return CR_MOVE;
    if (!lab_sized(c->backup,c->bytes)) return CR_RECOVER;
    if (!lab_stopping()) FIO_RenameFile(c->tmp,c->path);
    if (lab_sized(c->path,c->total) && !lab_exists(c->tmp)) return CR_SAVED;
    if (lab_vacant(c->path) && !lab_stopping())
        FIO_RenameFile(c->backup,c->path);
    return lab_sized(c->path,c->bytes) && !lab_exists(c->backup)?CR_RESTORED:CR_RECOVER;
}

static int cr_develop(struct lab_request *j,const char *raw,unsigned bytes,unsigned hash)
{
    struct cr_job c={.shot=j,.path=raw,.jpg_bytes=bytes,.jpg_hash=hash};
    if (!cr_running(&c) || !lab_pause(j->token,0)) return CR_CHANGED;
    if (FIO_GetFileSize(raw,&c.bytes) || c.bytes<2*1024*1024u ||
        c.bytes>64*1024*1024u || bytes<8192 || bytes>40*1024*1024u) return CR_LAYOUT;
    snprintf(c.backup,sizeof(c.backup),"ML/FILM/BACKUP/%s",raw+8);
    snprintf(c.tmp,sizeof(c.tmp),"ML/FILM/OUT/%s",raw+8);
    if (strlen(c.backup)!=36 || strlen(c.tmp)!=33 || c.tmp[20]!='/') return CR_LAYOUT;
    memcpy(c.tmp+29,".TMP",5);
    if (j->restart && lab_exists(c.tmp))
    {
        /* Keep interrupted candidates. Never reuse an uncertain path. */
        for (unsigned k=0;k<32 && lab_exists(c.tmp);k++)
            snprintf(c.tmp+29,5,".R%02d",k);
    }
    if (lab_exists(c.backup) || lab_exists(c.tmp)) return CR_COLLISION;
    struct card_info *card=get_ml_card();
    if (!card || card->free_space_raw<=0 || card->cluster_size<=0 ||
        (uint64_t)card->free_space_raw*card->cluster_size <
        (uint64_t)c.bytes+bytes+16u*1024*1024) return CR_SPACE;
    unsigned limit=65536u;
#ifdef S28_CR_TRACE
    limit=lab_chunk_cap();
    if (limit!=65536u && limit!=32768u && limit!=16384u && limit!=8192u) limit=65536u;
#endif
    for (unsigned pass=0;pass<2 && !c.a;pass++)
    {
        if (pass) lab_discard_spare();
        cr_pair(&c,limit);
    }
    if (!c.a) return CR_MEMORY;
    unsigned start=get_ms_clock();
    int result=q_source_ok(j,1)?cr_prepare(&c):CR_CHANGED;
    if (!result)
    {
        cr_expand(&c);
        c.tmp[20]=0;
        if (!is_dir(c.tmp)) FIO_CreateDirectory(c.tmp);
        if (!is_dir(c.tmp)) result=CR_IO;
        c.tmp[20]='/';
    }
    lab_diag.cr_phase[0]=(unsigned)get_ms_clock()-start;
    for (unsigned phase=1;phase<=3 && !result;phase++)
    {
        unsigned wait=lab_diag.wait;
        start=get_ms_clock();
        if (phase==3) cr_trim(&c);
        result=phase==3?cr_commit(&c):cr_copy(&c,phase==2);
        unsigned elapsed=(unsigned)get_ms_clock()-start;
        unsigned paused=lab_diag.wait-wait;
        lab_diag.cr_phase[phase]=elapsed>paused?elapsed-paused:0;
    }
    studio_rt_trace(ST_EV_CARD,result,c.cap);
    if (c.created && result!=CR_SAVED && result!=CR_RECOVER && !lab_stopping() &&
        get_shooting_card()==get_ml_card()) FIO_RemoveFile(c.tmp);
    cr_drop(&c);
    return result;
}
