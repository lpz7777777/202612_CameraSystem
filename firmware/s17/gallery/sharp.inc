/* SPDX-License-Identifier: GPL-2.0-or-later
 * Single photographs never enter the EXIF-thumbnail path. */
#include "filter.inc"

static void pv_progress(const struct pview_item *it,int z,unsigned percent);
static int pv_contact(int pos,unsigned total,struct pv_frame *dst)
{
    void *raw=pv_mem(PV_ARENA+8,0);
    uint8_t *tile=pv_mem(160*120*3,0);
    int count=0;
    for (int i=0;i<PV_PARTS;i++) memset(dst->part[i],0,PV_PART);
    if (raw && tile)
    {
        int from=pos-pos%9;
        for (int i=0;i<9 && from+i<pview_count && pv_reading();i++)
        {
            struct pview_item ref=pv_item(from+i,total,0);
            if (!pv_thumbnail(&ref,pv_aligned(raw),tile)) continue;
            for (int y=0;y<144;y++)
            {
                uint32_t line[PVIEW_W/2];
                uint32_t *out=pv_at(dst,24+y+i/3*144)+18+(i%3)*108;
                pview_line(line,tile+(7+y*106/144)*480,160);
                for (int x=0;x<108;x++) out[x]=line[3*x+1];
            }
            ++count;++pv_tiles;
        }
    }
    studio_rt_free(tile);studio_rt_free(raw);
    return count && pv_reading();
}
/* PV14 disk format stays 648x432. Expand backwards in-place ONLY for the
 * verified interim frame on a recent film shot, before reading the JPEG. */
static PV_O2 void pv_expand(struct pv_frame *f)
{
    uint32_t row[PVIEW_W/2];
    for (int y=LCDH-1;y>=0;y--)
    {
        unsigned at=(y*9/10)*PV_LINE;
        unsigned seg=at/PV_PART,off=at%PV_PART;
        unsigned first=MIN(PV_LINE,PV_PART-off);
        memcpy(row,f->part[seg]+off,first);
        if (first<PV_LINE) memcpy((char *)row+first,f->part[seg+1],PV_LINE-first);
        uint32_t *out=pv_at(f,y);
        for (int x=0;x<360;x++) out[x]=row[x*9/10];
    }
}
static int pv_scaled(const struct pview_item *it,struct pv_frame *dst,int z,int dx,int dy)
{
    /* Overall 1/4 IDCT, 2x 1/2 IDCT, 4x and 1:1 full IDCT. A native
     * pixel crop stays exactly 720x480, without resampling or sharpening. */
    unsigned div=z==0?4:z==1?2:1;
    unsigned bytes=div==1 ? 128*1024:64*1024;
    struct gallery_io g;
    unsigned start=get_ms_clock();
    unsigned w=0,h=0,progress=0;
    unsigned status=1;
    int success=0;
    uint8_t *row=0;
    struct pv_lines *lines=0;
    void *raw=0;
    pv_rows=0;
    ++pview_fallbacks;
    if (!gallery_open(&g,it)) goto done;
    g.check=!z && it->checksum;
    g.io.checksum=2166136261u;
    status=2;
    raw=pv_mem(bytes+8,0);
    if (!raw) goto done;
    void *arena=pv_aligned(raw);
    status=3;
    if (!lab_jpeg.scaled_open(arena,bytes,gallery_read,&g,&w,&h,div) ||
        !w || !h || w>5184 || h>3456) goto done;
    unsigned ww=z==3 ? MIN(w,720u):w>>z;
    unsigned hh=z==3 ? MIN(h,480u):h>>z;
    if (!ww || !hh) goto done;
    int cx=(int)(((2592+dx)*w+2592u)/5184u);
    int cy=(int)(((1728+dy)*h+1728u)/3456u);
    unsigned left=MIN(w-ww,(unsigned)MAX(0,cx-(int)ww/2));
    unsigned top=MIN(h-hh,(unsigned)MAX(0,cy-(int)hh/2));
    int reduce=ww==1296 && hh==864;
    int one=ww==720 && hh==480;
    status=2;
    row=pv_mem(3*w,0);
    if (!row) goto done;
    if (!one)
    {
        lines=pv_mem(sizeof(*lines),0);
        if (!lines) goto done;
    }
    if (lab_jpeg.window && ww<w) lab_jpeg.window(arena,left,ww);
    status=4;
    unsigned begin=0;
    if (top && lab_jpeg.detail_skip)
    {
        while (begin<top)
        {
            if (!pv_reading()) goto done;
            unsigned to=MIN(top,begin+64);
            if (!lab_jpeg.detail_skip(arena,to)) goto done;
            begin=to;pv_rows=begin;
            if (!(begin&255u)) msleep(10);
            pv_progress(it,z,100u*begin/(top+hh));
        }
    }
    status=5;
    unsigned next=0;
    for (unsigned i=begin;i<top+hh;i++)
    {
        if (!pv_reading() || !lab_jpeg.read(arena,row)) goto done;
        if (!(i&31))
        {
            pv_rows=i;
            unsigned pct=100u*i/(top+hh);
            if (pct>progress) pv_progress(it,z,pct);
            progress=pct;
            if (!(i&255) && i) msleep(10);
        }
        if (i<top) continue;
        unsigned y=i-top;
        const uint8_t *s=row+3*left;
        if (one)
            pv_pack720(pv_at(dst,next++),s);
        else if (reduce)
        {
            pv_horizontal(lines->ring[y&7],s);
            while (next<480)
            {
                int bottom=(int)(next/5)*9+pv_start[next%5]+7;
                if ((int)y<MIN(863,bottom)) break;
                pv_vertical(lines,next);
                pv_pack720(pv_at(dst,next++),lines->rgb);
            }
        }
        else
        {
            /* Smaller JPEG sizes use a bounded fit. No read outside the
             * decoder row even when the dimensions are odd. */
            while (next<480 && next*hh<(y+1)*480u)
            {
                unsigned step=(ww<<16)/720,phase=step/2;
                for (int x=0;x<720;x++,phase+=step)
                    memcpy(lines->rgb+3*x,s+3*(phase>>16),3);
                pv_pack720(pv_at(dst,next++),lines->rgb);
            }
        }
    }
    status=6;
    if (next!=480 || !pv_reading() || lab_abort(g.io.token)) goto done;
    if (!z && !lab_jpeg.finish(arena)) goto done;
    status=7;
    if (g.check && (g.io.written!=it->bytes || g.io.checksum!=it->checksum)) goto done;
    success=1;
done:
    gallery_release(&g);
    studio_rt_free(lines);studio_rt_free(row);studio_rt_free(raw);
    if (!pv_reading()) {++pv_cancelled;return 0;}
    if (success)
    {
        if (!pv_background) pv_cost=(unsigned)get_ms_clock()-start;
        return 1;
    }
    if (g.expiry) ++pv_timeout;
    pv_last_error=g.expiry?8:status;
    ++pv_bad;
    return 0;
}
