/* SPDX-License-Identifier: GPL-2.0-or-later
 * One cancellable reader for EXIF thumbnails and on-demand detail.
 * These paths cannot create files or reference the matching CR2. */
struct gallery_io {struct lab_io io;unsigned start,limit;};
static int gallery_read(void *ctx,unsigned char *dest,unsigned n)
{
    struct gallery_io *r=ctx;
    if (!pv_reading() || (unsigned)(get_ms_clock()-r->start)>45000) return -1;
    int got=lab_read(&r->io,dest,n);
    if (got<=0 || (unsigned)got>r->limit-r->io.written) return -1;
    r->io.written+=got;
    return got;
}
static void gallery_release(struct gallery_io *g)
{
    if (g->io.in) FIO_CloseFile(g->io.in);
    studio_rt_free(g->io.dma);
}
static int gallery_open(struct gallery_io *g,const struct pview_item *it)
{
    memset(g,0,sizeof(*g));
    if (!pv_reading() || !lab_sized(it->path,it->bytes)) return 0;
    g->start=get_ms_clock();g->limit=it->bytes;
    g->io.token=lab_cancel;
    g->io.capacity=32768;
    g->io.dma=pv_mem(g->io.capacity,MEM_DMA);
    if (g->io.dma) g->io.push=g->io.dma;
    else g->io.dma=pv_mem(JS_CHUNK_BYTES,MEM_DMA);
    if (!g->io.dma) return 0;
    g->io.in=FIO_OpenFile(it->path,O_RDONLY|O_SYNC);
    return g->io.in!=0;
}

#define PV_ARENA (128*1024)
static void *pv_aligned(void *p)
{
    return (void *)(((uintptr_t)p+7)&~(uintptr_t)7);
}
static int pv_thumbnail(const struct pview_item *it,void *arena,unsigned char *tile)
{
    struct gallery_io g;
    int ok=gallery_open(&g,it) && lab_jpeg.tile_open(arena,PV_ARENA,gallery_read,&g,tile);
    gallery_release(&g);
    return ok;
}
static void pv_tile_draw(struct pv_frame *dst,unsigned char *tile,int cell)
{
    /* The 700D letterboxes a 3:2 photograph inside its 160x120 IFD1. */
    uint32_t line[PVIEW_W/2];
    int step=cell<0 ? 1:3;
    int width=PVIEW_W/step;
    for (int y=0;y<PVIEW_H/step;y++)
    {
        int row=7+(unsigned)y*step*106/PVIEW_H;
        uint32_t *out=pv_at(dst,y+(cell<0?0:(cell/3)*144));
        if (cell<0) pview_line(out,tile+row*480,160);
        else
        {
            out+=(cell%3)*108;
            pview_line(line,tile+row*480,160);
            for (int x=0;x<width/2;x++) out[x]=line[x*3];
        }
    }
}
static int pv_contact(int pos,unsigned total,struct pv_frame *out,int small)
{
    unsigned char *raw=pv_mem(PV_ARENA+8,0);
    unsigned char *tile=pv_mem(160*120*3,0);
    int valid=0;
    if (raw && tile)
    {
        int from=small ? pos:pos-pos%9;
        if (!small)
            for (int i=0;i<PV_PARTS;i++) memset(out->part[i],0,PV_PART);
        for (int i=0;i<(small?1:9) && from+i<pview_count && pv_reading();i++)
        {
            struct pview_item it=pv_item(from+i,total,0);
            if (pv_thumbnail(&it,pv_aligned(raw),tile))
            {
                pv_tile_draw(out,tile,small?-1:i);
                valid++;
                pv_tiles++;
            }
        }
    }
    studio_rt_free(tile);studio_rt_free(raw);
    return valid && pv_reading();
}

static void pv_magnify(struct pv_frame *dst,struct pv_frame *base,int z,int dx,int dy)
{
    int left=(2592+dx-(2592>>z))/8,top=(1728+dy-(1728>>z))/8;
    for (int y=0;y<PVIEW_H;y++)
    {
        unsigned char *s=(unsigned char *)pv_at(base,top+(y>>z));
        uint32_t *to=pv_at(dst,y);
        for (int x=0;x<PVIEW_W;x+=2)
        {
            unsigned idx=left+(x>>z);
            unsigned char *p=s+2*(idx&~1u);
            unsigned yy=s[2*idx+1];
            *to++=p[0] | yy<<8 | p[2]<<16 | yy<<24;
        }
    }
}
/* Decode the JPEG only through the final requested row. Neither the
 * complete RGB image nor a frame-sized contiguous allocation is needed. */
static int pv_original(const struct pview_item *it,struct pv_frame *dst,int z,int dx,int dy)
{
    struct gallery_io g;
    unsigned w=0,h=0;
    void *raw=pv_mem(PV_ARENA+8,0),*arena=pv_aligned(raw);
    unsigned char *row=pv_mem(5184*3,0);
    int ok=0;
    if (!gallery_open(&g,it) || !raw || !row ||
        !lab_jpeg.detail_open(arena,PV_ARENA,gallery_read,&g,&w,&h) ||
        w>5184 || h>3456 || w<PVIEW_W || h<PVIEW_H) goto done;
    unsigned ww=w>>z,hh=h>>z;
    unsigned left=MIN(w-ww,(unsigned)((2592+dx-(2592>>z))*w/5184u));
    unsigned top=MIN(h-hh,(unsigned)((1728+dy-(1728>>z))*h/3456u));
    unsigned next=0,begin=0;
    if (top && lab_jpeg.detail_skip)
    {
        while (begin<top)
        {
            if (!pv_reading()) goto done;
            unsigned to=MIN(begin+64,top);
            if (!lab_jpeg.detail_skip(arena,to)) goto done;
            begin=to;
            if (!(begin&255u)) msleep(10);
        }
    }
    for (unsigned i=begin;i<top+hh;i++)
    {
        if (!pv_reading() || !lab_jpeg.read(arena,row)) goto done;
        if ((i&127)==0) msleep(10);
        if (i<top) continue;
        while (next<PVIEW_H && next*hh<(i-top+1)*PVIEW_H)
        {
            pview_line(pv_at(dst,next),row+3*left,ww);
            ++next;
        }
    }
    ok=next==PVIEW_H && pv_reading();
done:
    gallery_release(&g);
    studio_rt_free(raw);studio_rt_free(row);
    return ok;
}

/* Read only the ordinary Canon little-endian EXIF fields used by INFO. */
static unsigned pv_u16(const unsigned char *s) {return s[0]|(s[1]<<8);}
static unsigned pv_u32(const unsigned char *s) {return pv_u16(s)|(pv_u16(s+2)<<16);}
static unsigned pv_field(const unsigned char *t,unsigned off,unsigned tag,unsigned type)
{
    if (off<8 || off>8100) return 0;
    unsigned n=pv_u16(t+off);
    if (n>128 || off+2+12*n>8100) return 0;
    for (unsigned i=0;i<n;i++)
    {
        const unsigned char *a=t+off+2+12*i;
        if (pv_u16(a)!=tag || pv_u16(a+2)!=type || pv_u32(a+4)!=1) continue;
        unsigned v=pv_u32(a+8);
        if (type!=5) return v;
        if (v<8 || v>8100) return 0;
        unsigned num=pv_u32(t+v),den=pv_u32(t+v+4);
        if (!num || !den || num>10000000u || den>10000000u) return 0;
        return tag==0x829a ? den/num:(num*10+den/2)/den;
    }
    return 0;
}
static void pv_exif(char *s,const struct pview_item *it)
{
    snprintf(s,80,"%s    %d KB",it->path+8,it->bytes/1024);
    unsigned char *d=pv_mem(8192,MEM_DMA);
    FILE *f=d?FIO_OpenFile(it->path,O_RDONLY|O_SYNC):0;
    if (f && FIO_ReadFile(f,d,8192)==8192)
    {
        for (int i=6;i<=64;i++)
        {
            if (memcmp(d+i,"Exif\0\0II\x2a\0",10)) continue;
            const unsigned char *t=d+i+6;
            unsigned ex=pv_field(t,pv_u32(t+4),0x8769,4);
            unsigned iso=pv_field(t,ex,0x8827,3),tv=pv_field(t,ex,0x829a,5);
            unsigned av=pv_field(t,ex,0x829d,5),mm=pv_field(t,ex,0x920a,5);
            if (tv && tv<=10000 && av && av<1500 && iso && iso<=25600 && mm<50000)
                snprintf(s,80,"%dmm    f/%d.%d    1/%d    ISO %d",mm/10,av/10,av%10,tv,iso);
            break;
        }
    }
    if (f) FIO_CloseFile(f);
    studio_rt_free(d);
}

