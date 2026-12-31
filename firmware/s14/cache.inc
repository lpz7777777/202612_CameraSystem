/* SPDX-License-Identifier: GPL-2.0-or-later
 * A bounded preview ring. Never needed to publish or recover a photo.
 * The renderer only uses a slot registered after successful publication
 * in this boot. No preexisting unrecognized file is truncated. */
enum { PV_HEADER=256, PV_LINE=PVIEW_W*2, PV_PIXELS=PV_LINE*PVIEW_H,
       PV_LENGTH=PV_HEADER+PV_PIXELS, PV_STRIPE=32768 };
static const char pv_magic[16]="STUDIO-PV14-YUV";
struct lab_cache {
    FILE *fp;
    unsigned char *dma;
    unsigned rows,used,capacity,hash,head,slot;
    int owned,ready;
};
static void pv_name(char *name,unsigned slot)
{
    snprintf(name,40,"ML/FILM/PV/PV%02d.BIN",slot);
}
static void lab_cache_drop(struct lab_cache *c)
{
    if (c->fp) FIO_CloseFile(c->fp);
    if (c->dma) free(c->dma);
    if (c->owned && !lab_stopping())
    {
        char name[40];
        pv_name(name,c->slot);
        FIO_RemoveFile(name);
    }
    c->fp=0;c->dma=0;c->ready=c->owned=0;
}
static void lab_cache_open(struct lab_cache *c,struct lab_request *j)
{
    if (lab_abort(j->token) || lab_yield_needed()) return;
    for (unsigned cap=PV_STRIPE;cap>=PV_LINE*6;cap/=2)
    {
        c->dma=__mem_malloc(cap,MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__);
        if (c->dma) {c->capacity=cap;break;}
    }
    if (!c->dma) return;
    c->slot=pview_total%PVIEW_MAX;
    char name[40];
    pv_name(name,c->slot);
    if (!is_dir("ML/FILM/PV")) FIO_CreateDirectory("ML/FILM/PV");
    if (!is_dir("ML/FILM/PV")) goto fail;
    if (lab_exists(name))
    {
        if (!lab_sized(name,PV_LENGTH)) goto fail;
        FILE *prev=FIO_OpenFile(name,O_RDONLY|O_SYNC);
        if (!prev) goto fail;
        int found=FIO_ReadFile(prev,c->dma,PV_HEADER);
        FIO_CloseFile(prev);
        if (found!=PV_HEADER || memcmp(c->dma,pv_magic,sizeof(pv_magic)) ||
            c->dma[16]!=c->slot || c->dma[17]!=14) goto fail;
    }
    if (lab_abort(j->token)) goto fail;
    c->fp=FIO_CreateFile(name);
    if (!c->fp) goto fail;
    c->owned=1;
    memset(c->dma,0,PV_HEADER);
    memcpy(c->dma,pv_magic,sizeof(pv_magic));
    c->dma[16]=c->slot;c->dma[17]=14;c->dma[18]=j->id;
    memcpy(c->dma+32,j->path,30);
    c->hash=2166136261u;
    /* Keep all transfers aligned to 512-byte sectors, including the
     * first and last block. Header and image have a joint sector boundary. */
    c->used=PV_HEADER;
    return;
fail:
    lab_cache_drop(c);
}
/* js_screen consumes the just-encoded 8-row MCU band. Reuse the idle
 * filter row. Only this conversion uses a small cached line on the stack. */
static void lab_cache_row(struct lab_cache *c,void *arena,unsigned char *rgb)
{
    uint32_t line[PVIEW_W/2];
    if (!lab_jpeg.screen(arena,rgb)) {lab_cache_drop(c);return;}
    pview_line(line,rgb,PVIEW_W);
    c->hash=lab_sum(c->hash,(unsigned char *)line,PV_LINE);
    for (unsigned offset=0;offset<PV_LINE;)
    {
        unsigned n=MIN(c->capacity-c->used,PV_LINE-offset);
        memcpy(c->dma+c->used,(unsigned char *)line+offset,n);
        c->used+=n;offset+=n;
        if (c->used==c->capacity)
        {
            if (FIO_WriteFile(c->fp,c->dma,c->used)!=(int)c->used) {lab_cache_drop(c);return;}
            c->used=0;
        }
    }
    c->rows++;
}
static void lab_cache_end(struct lab_cache *c,unsigned head)
{
    if (!c->fp) return;
    if (c->used && FIO_WriteFile(c->fp,c->dma,c->used)!=(int)c->used) {lab_cache_drop(c);return;}
    c->used=0;
    FIO_CloseFile(c->fp);c->fp=0;
    free(c->dma);c->dma=0;
    char name[40];
    pv_name(name,c->slot);
    if (c->rows!=PVIEW_H || c->used || !head || !lab_sized(name,PV_LENGTH))
        lab_cache_drop(c);
    else {c->head=head;c->ready=1;}
}
