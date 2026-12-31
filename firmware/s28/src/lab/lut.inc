/* SPDX-License-Identifier: GPL-2.0-or-later
 * Only the worker owns these allocations. The prefix is private, never
 * visible to the codec. On-card format, header checksum and recipe hash
 * cover exactly the same bytes as in the original continuous file. */
#include "lut_abi.inc"
struct lab_lut_owner {unsigned len,parts;};
static const struct lab_lut_owner *lab_lut_owner(const void *bin)
{
    return ((const struct lab_lut_owner *)bin)-1;
}
static unsigned lab_lut_len(const void *bin)
{
    return bin ? lab_lut_owner(bin)->len : 0;
}
static unsigned lab_lut_parts(const void *bin)
{
    return bin ? lab_lut_owner(bin)->parts : 0;
}
static void lab_lut_free(void *bin)
{
    if (!bin) return;
    struct lab_lut_owner *own=(struct lab_lut_owner *)bin-1;
    if (own->len==SF27_TAG) {
        struct sf27_view *v=bin;
        for (unsigned i=0;i<own->parts;i++) free(v->page[i]);
    }
    free(own);
}
static unsigned lab_lut_sum(const void *bin)
{
    if (!bin) return 0;
    if (lab_lut_len(bin)==FILM_BIN_SIZE) return lab_sum(2166136261u,bin,FILM_BIN_SIZE);
    const struct sf27_view *v=bin;
    if (v->magic!=SF27_MAGIC || v->count!=lab_lut_parts(bin) || v->count>SF27_MAX) return 0;
    unsigned sum=lab_sum(2166136261u,v->header,64),total=0;
    for (unsigned i=0;i<v->count;i++) {
        unsigned n=v->planes[i];
        if (!v->page[i] || !n || n>33-total) return 0;
        total+=n;
        sum=lab_sum(sum,v->page[i],n*SF27_PLANE);
    }
    return total==33 ? sum : 0;
}
static void *lab_lut_block(int pinned,unsigned bytes)
{
    return pinned ? lab_pin(bytes) : lab_alloc(bytes);
}
static void *lab_lut_take(int pinned)
{
    struct lab_lut_owner *own=lab_lut_block(pinned,sizeof(*own)+FILM_BIN_SIZE);
    if (own) {
        own->len=FILM_BIN_SIZE; own->parts=1;
        return own+1;
    }
    /* Retain successful pages if only a smaller subsequent hole fits.
     * Minimum 3 planes except for the final partial group. */
    own=lab_lut_block(pinned,sizeof(*own)+sizeof(struct sf27_view));
    if (!own) return 0;
    own->len=SF27_TAG; own->parts=0;
    struct sf27_view *v=(void *)(own+1);
    memset(v,0,sizeof(*v));
    v->magic=SF27_MAGIC;
    unsigned layer=0,limit=11,blue=0;
    while (layer<33) {
        unsigned n=MIN(limit,33-layer);
        unsigned char *p=lab_lut_block(pinned,n*SF27_PLANE);
        if (!p) {
            if (n<=3 || lab_stopping()) {lab_lut_free(v);return 0;}
            limit=n>6 ? 6 : 3;
            continue;
        }
        v->page[own->parts]=p;
        v->planes[own->parts++]=n;
        for (;blue<256 && ((blue+4)>>3)<layer+n;blue++)
            v->blue[blue]=p+(((blue+4)>>3)-layer)*SF27_PLANE;
        layer+=n;
    }
    v->count=own->parts;
    return v;
}
static void *lab_get_lut(unsigned id,int *error,int *pin,unsigned char *scratch)
{
    if (error) *error=41;
    if (pin) *pin=0;
    if (!id || id>10 || lab_stopping()) return 0;
    char name[32];
    snprintf(name,sizeof(name),"ML/FILM/%02d.BIN",id);
    if (!lab_sized(name,FILM_BIN_SIZE)) return 0;
    void *bin=pin ? lab_lut_take(1) : 0;
    int pinned=!!bin;
    if (!bin && !lab_stopping()) bin=lab_lut_take(0);
    unsigned char *io=scratch ? scratch : lab_dma();
    if (error && (!bin || !io)) *error=63;
    FILE *fp=bin && io && !lab_stopping() ? FIO_OpenFile(name,O_RDONLY|O_SYNC) : 0;
    unsigned done=0;
    if (fp) {
        struct sf27_view *v=lab_lut_len(bin)==SF27_TAG ? bin : 0;
        unsigned char *dst=bin;
        unsigned left=v ? 64 : FILM_BIN_SIZE,part=0;
        while (done<FILM_BIN_SIZE && !lab_stopping()) {
            int n=MIN(JS_CHUNK_BYTES,FILM_BIN_SIZE-done);
            if (FIO_ReadFile(fp,io,n)!=n) break;
            unsigned pos=0;
            while (pos<(unsigned)n) {
                if (!left) {
                    dst=v->page[part];
                    left=v->planes[part++]*SF27_PLANE;
                }
                unsigned k=MIN((unsigned)n-pos,left);
                memcpy(dst,io+pos,k);
                dst+=k;pos+=k;left-=k;
            }
            done+=n;
        }
        FIO_CloseFile(fp);
    }
    if (!scratch) free(io);
    if (done!=FILM_BIN_SIZE) {lab_lut_free(bin);return 0;}
    if (pin) *pin=pinned;
    return bin;
}
