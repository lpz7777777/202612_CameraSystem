/* SPDX-License-Identifier: GPL-2.0-or-later
 * EOS 700D Studio. Fixed-point RGB scanline processor. No FIO, allocator
 * or global mutable data. The look is applied after JPEG decompression.
 */
#include <stdint.h>
#include "color.h"
#include "constants.h"

#define SF_MAGIC 0x46313153u  /* S11F, little endian */
#define SF_SPAN 44           /* maximum vertical reach in source pixels */
#define SF_MIN(a,b) ((a)<(b)?(a):(b))
#define SF_MAX(a,b) ((a)>(b)?(a):(b))
#define SF_CLAMP(x,n) ((x)<0?0:((x)>=(n)?(n)-1:(x)))

/* Pointers are first to preserve natural alignment, including host tests. */
struct sf_ctx {
    const uint16_t *lut;
    uint8_t *rgb;
    uint16_t *sharp_ring, *luma, *sources, *nearline, *farline, *tmp;
    uint16_t *halo[2], *sharpen, *texture;
    uint32_t *local, *accum, *vertical;
    unsigned magic, seed, halo_gain, mono;
    int w, h, step, gw, gh, radius, near, far1, far2, reach, delay;
    int next_in, next_out, halo_index;
};

static struct sf_ctx *sf_ctx_ptr(void *work)
{
    return (struct sf_ctx *)(((uintptr_t)work+7u) & ~(uintptr_t)7);
}

static unsigned sf_shape(struct sf_ctx *f, unsigned w, unsigned h)
{
    if (!w || !h || w>FILM_MAX_EDGE || h>FILM_MAX_EDGE) return 0;
    unsigned L=SF_MAX(w,h);
    int near=SF_MAX(1,(int)((L+195)/390));
    int far=SF_MAX(2,(int)((L+59)/118));
    int step=near>=8 ? 4 : near>=4 ? 2 : 1;
    f->w=(int)w; f->h=(int)h;
    f->step=step;
    f->gw=(f->w+step-1)/step;
    f->gh=(f->h+step-1)/step;
    f->radius=SF_MAX(1,(int)((L+900)/1800));
    f->near=SF_MAX(1,(near+step/2)/step);
    f->far1=SF_MIN((far+step/2)/step, SF_SPAN/step-1);
    f->far2=SF_MIN(f->far1, SF_SPAN/step-f->far1);
    f->reach=SF_MAX(2*f->near,f->far1+f->far2);
    /* Interpolation needs both adjacent block centres. Keep an extra
     * source slot in case a short final block completes one row early. */
    f->delay=SF_MIN(f->h-1, f->reach*step + step-1 + step/2);
    unsigned small=f->gw, rows=2*f->reach+2;
    unsigned bytes=4u+(unsigned)sizeof(*f)+4*(w+2*small)
        +2*((3*f->radius+4)*w+(rows+3)*small+1021+256)
        +3*w*(f->delay+1);
    return (bytes+7u)&~7u;
}

unsigned film_workspace(unsigned width, unsigned height)
{
    struct sf_ctx f;
    return sf_shape(&f,width,height);
}

static unsigned sf_le32(const uint8_t *b)
{
    return b[0] | (unsigned)b[1]<<8 | (unsigned)b[2]<<16 | (unsigned)b[3]<<24;
}

static int sf_valid(const uint8_t *b, unsigned id)
{
    if (id<1 || id>10 || sf_le32(b)!=SF_MAGIC ||
        b[4]!=1 || b[5]!=64 || b[6]!=33 || b[7]!=id ||
        sf_le32(b+8)!=FILM_BIN_SIZE || sf_le32(b+12)!=35937u ||
        b[20]>100 || b[21]>100 || b[22]>100 || b[23]>1 || b[27]!=100) return 0;
    uint32_t hash=2166136261u;
    for (unsigned i=0; i<FILM_BIN_SIZE; ++i)
        if (i<16 || i>=20) hash=(hash^b[i])*16777619u;
    return hash==sf_le32(b+16);
}

int film_init(void *work, unsigned bytes, const void *bin, unsigned len,
              unsigned id, unsigned width, unsigned height)
{
    if (!work || !bin || ((uintptr_t)work&3) || ((uintptr_t)bin&3) ||
        len!=FILM_BIN_SIZE || bytes<sizeof(struct sf_ctx)+4) return 0;
    uintptr_t a=(uintptr_t)work, d=(uintptr_t)bin;
    if (a<=d ? d-a<bytes : a-d<len) return 0;
    struct sf_ctx *f=sf_ctx_ptr(work);
    f->magic=0;
    unsigned need=sf_shape(f,width,height);
    const uint8_t *b=(const uint8_t *)bin;
    if (!need || need>bytes || !sf_valid(b,id)) return 0;
    f->lut=(const uint16_t *)(b+64);
    f->seed=0x71c59a3du;
    f->halo_gain=(b[21]*185u*4096u+12750)/25500;  /* 1.85/255 in Q12 */
    unsigned sharp=(b[22]*22u*4096u+500)/1000;    /* .022 in Q12 */
    f->mono=b[23];
    f->next_in=f->next_out=0; f->halo_index=-1;
    f->local=(uint32_t *)(f+1);
    f->accum=f->local+width;
    f->vertical=f->accum+f->gw;
    f->texture=(uint16_t *)(f->vertical+f->gw);
    f->sharpen=f->texture+256;
    f->sharp_ring=f->sharpen+1021;
    for (int i=0;i<256;++i) f->texture[i]=sf_grain[i]*b[20];
    for (int i=0;i<1021;++i) f->sharpen[i]=(sf_sharp[i]*sharp+2048)>>12;
    f->luma=f->sharp_ring+(2*f->radius+1)*width;
    f->halo[0]=f->luma+(f->radius+1)*width;
    f->halo[1]=f->halo[0]+width;
    f->sources=f->halo[1]+width;
    f->nearline=f->sources+(2*f->reach+2)*f->gw;
    f->farline=f->nearline+f->gw;
    f->tmp=f->farline+f->gw;
    f->rgb=(uint8_t *)(f->tmp+f->gw);
    for (unsigned i=0;i<width;++i) f->local[i]=0;
    for (unsigned i=0;i<(2*f->radius+1)*width;++i) f->sharp_ring[i]=0;
    f->magic=SF_MAGIC;
    return 1;
}

/* Rec.709 luma in Q8.8. All edges, highlights and noise masks are
 * computed on the input, before the color transform. */
static __attribute__((always_inline)) inline unsigned sf_y(const uint8_t *p)
{
    return (3483u*p[0]+11718u*p[1]+1183u*p[2]+32)>>6;
}
static __attribute__((always_inline)) inline unsigned sf_light(const uint8_t *p, unsigned y)
{
    unsigned peak=SF_MAX(p[0],SF_MAX(p[1],p[2]));
    return (sf_peak[peak]*sf_luma[y]+2048)>>12;
}

static void sf_store(struct sf_ctx *f, const uint8_t *src)
{
    int y=f->next_in++, w=f->w, s=f->step;
    uint8_t *row=f->rgb+(y%(f->delay+1))*w*3;
    int j=y&(s-1), block=y/s;
    int i=0;
    for (int end=w/s;i<end;++i)
    {
        unsigned sum=j ? f->accum[i] : 0;
        for (int k=0;k<s;++k)
        {
            unsigned peak=SF_MAX(src[0],SF_MAX(src[1],src[2]));
            if (peak>=184) sum+=sf_light(src,(sf_y(src)+128)>>8);
            row[0]=src[0]; row[1]=src[1]; row[2]=src[2];
            src+=3; row+=3;
        }
        f->accum[i]=sum;
    }
    if (i<f->gw)
    {
        unsigned sum=j ? f->accum[i] : 0;
        unsigned value=0;
        for (int k=0;k<s;++k)
        {
            if (i*s+k<w)
            {
                value=sf_light(src,(sf_y(src)+128)>>8);
                row[0]=src[0]; row[1]=src[1]; row[2]=src[2];
                src+=3; row+=3;
            }
            sum+=value;
        }
        f->accum[i]=sum;
    }
    if (j==s-1 || y==f->h-1)
    {
        uint16_t *out=f->sources+(block%(2*f->reach+2))*f->gw;
        unsigned scale=(1u<<18)/((j+1)*s);
        for (int i=0;i<f->gw;++i)
            out[i]=(uint16_t)((f->accum[i]*scale+(1u<<17))>>18);
    }
}

/* Horizontally clamped box. At most 89 samples in Q12. */
static void sf_box(const uint16_t *in, uint16_t *out, int size, int r)
{
    unsigned count=2*r+1, scale=((1u<<18)+count/2)/count;
    unsigned sum=in[0]*(r+1);
    for (int i=1;i<=r;++i) sum+=in[SF_MIN(size-1,i)];
    for (int x=0;x<size;++x)
    {
        out[x]=(uint16_t)((sum*scale+(1u<<17))>>18);
        sum+=in[SF_MIN(size-1,x+r+1)]-in[SF_MAX(0,x-r)];
    }
}

/* Apply both vertical boxes with their individual clamp boundaries.
 * Accumulate the coefficients once per row, then walk contiguous samples.
 * The two horizontal passes commute with both vertical passes. */
static void sf_halo_band(struct sf_ctx *f, int y, int a, int b, uint16_t *out)
{
    int reach=a+b, width=f->gw;
    uint16_t weight[2*SF_SPAN+1];
    for (int i=0;i<=2*reach;++i) weight[i]=0;
    for (int j=-b;j<=b;++j)
    {
        int centre=SF_CLAMP(y+j,f->gh);
        for (int i=-a;i<=a;++i)
            ++weight[reach+SF_CLAMP(centre+i,f->gh)-y];
    }
    for (int x=0;x<width;++x) f->vertical[x]=0;
    for (int k=-reach;k<=reach;++k)
    {
        unsigned gain=weight[k+reach];
        if (!gain) continue;
        const uint16_t *src=f->sources+((y+k)%(2*f->reach+2))*width;
        for (int x=0;x<width;++x) f->vertical[x]+=gain*src[x];
    }
    unsigned n=(2*a+1)*(2*b+1), scale=((1u<<18)+n/2)/n;
    for (int x=0;x<width;++x)
        out[x]=(uint16_t)((f->vertical[x]*scale+(1u<<17))>>18);
    sf_box(out,f->tmp,width,a);
    sf_box(f->tmp,out,width,b);
}

static void sf_halo_line(struct sf_ctx *f,int y)
{
    sf_halo_band(f,y,f->near,f->near,f->nearline);
    sf_halo_band(f,y,f->far1,f->far2,f->farline);
    uint16_t *out=f->halo[y&1];
    for (int i=0;i<f->gw;++i)
        f->tmp[i]=(uint16_t)((2499u*f->nearline[i]+1597u*f->farline[i]+2048)>>12);
    int s=f->step;
    for (int x=0;x<f->w;++x)
    {
        int u=x+s/2;
        int i=(s==1?u:s==2?u>>1:u>>2);
        int t=s==1?2:2*(u&(s-1))+1;
        int value=(2*s-t)*f->tmp[SF_MAX(0,i-1)]+t*f->tmp[SF_MIN(f->gw-1,i)];
        out[x]=(uint16_t)((value+s)>>(s==1?1:s==2?2:3));
    }
    f->halo_index=y;
}

/* Full-resolution rolling box for unsharp mask, with replicated borders. */
static void sf_sharp_push(struct sf_ctx *f, int y)
{
    int r=f->radius, n=2*r+1, w=f->w;
    const uint8_t *src=f->rgb+(SF_CLAMP(y,f->h)%(f->delay+1))*w*3;
    uint16_t *slot=f->sharp_ring+((y+r)%n)*w;
    /* Keep r extra luma lines to avoid recomputing Y in sf_render. */
    uint16_t *luma=f->luma+((y+r)%(r+1))*w;
    for (int x=0;x<w;++x) luma[x]=(uint16_t)sf_y(src+3*x);
    unsigned scale=(65536u+n/2)/n;
    unsigned sum=luma[0]*(r+1);
    for (int i=1;i<=r;++i) sum+=luma[SF_MIN(w-1,i)];
    for (int x=0;x<w;++x)
    {
        unsigned value=(sum*scale+32768u)>>16;
        f->local[x]+=value-slot[x];
        slot[x]=(uint16_t)value;
        sum+=luma[SF_MIN(w-1,x+r+1)]-luma[SF_MAX(0,x-r)];
    }
}

static __attribute__((always_inline)) inline int sf_random(uint32_t *seed)
{
    *seed=(*seed)*1664525u+1013904223u;
    return (int)(*seed>>18);
}

static __attribute__((always_inline)) inline uint8_t sf_channel(
    const uint16_t *p, int a, int c, int u, int v, int w, int detail, int gain)
{
    unsigned sum=p[0]*(255-u)+p[a]*(u-v)+p[a+c]*(v-w)+p[3369]*w;
    int mapped=(int)((sum+(sum>>16)+128u)>>8);
    int value=(mapped+detail+(((65280-mapped)*gain+2048)>>12)+128)>>8;
    if ((unsigned)value>255u) value=value<0 ? 0 : 255;
    return (uint8_t)value;
}

/* Tetrahedral interpolation in a 33^3 RGB cube (R changes fastest).
 * For byte c, floor(c*32/255) == c>>3 except for white, which uses
 * cell 31 with weight 255. All four barycentric weights sum to 255.
 * The accumulated Q0.16 result is converted directly into Q8.8. */
static __attribute__((noinline)) void sf_map(const uint16_t *lut, const uint8_t *src,
                          uint8_t *dst, int detail, unsigned halo, unsigned mono)
{
    unsigned r=src[0], g=src[1], b=src[2];
    const uint16_t *base=lut+3*((r>>3)+33*((g>>3)+33*(b>>3)));
    int u=((r&7)<<5)+(r>>3), v=((g&7)<<5)+(g>>3), w=((b&7)<<5)+(b>>3);
    int a=3,c=99,t;
    if (u<v) {t=u;u=v;v=t;a=99;c=3;}
    if (v<w) {
        t=v;v=w;w=t;c=3267;
        if (u<v) {t=u;u=v;v=t;c=a;a=3267;}
    }
    /* Unroll all channels so the common zero-halo path skips glow math. */
    if (!halo)
    {
        dst[0]=sf_channel(base,a,c,u,v,w,detail,0);
        dst[1]=sf_channel(base+1,a,c,u,v,w,detail,0);
        dst[2]=sf_channel(base+2,a,c,u,v,w,detail,0);
        return;
    }
    dst[0]=sf_channel(base,a,c,u,v,w,detail,(int)halo);
    if (mono) { dst[1]=dst[0]; dst[2]=dst[0]; return; }
    dst[1]=sf_channel(base+1,a,c,u,v,w,detail,(halo*1229+2048)>>12);
    dst[2]=sf_channel(base+2,a,c,u,v,w,detail,(halo*532+2048)>>12);
}

static void sf_render(struct sf_ctx *f, uint8_t *dst)
{
    int y=f->next_out++, s=f->step, r=f->radius;
    int u=y+s/2, i=u/s;
    int mix=s==1?2:2*(u&(s-1))+1;
    int shift=s==1?1:s==2?2:3;
    int hi=SF_MIN(f->gh-1,i), lo=SF_MAX(0,i-1);
    if (hi>f->halo_index) sf_halo_line(f,hi);
    if (!y) for (int j=-r;j<r;++j) sf_sharp_push(f,j);
    sf_sharp_push(f,y+r);
    const uint8_t *p=f->rgb+(y%(f->delay+1))*f->w*3;
    const uint16_t *top=f->halo[lo&1], *bottom=f->halo[hi&1];
    const uint16_t *line=f->luma+((y+r)%(r+1))*f->w;
    unsigned scale=(65536u+r)/(2*r+1);
    uint32_t seed=f->seed;
    for (int x=0;x<f->w;++x,p+=3,dst+=3)
    {
        unsigned luma=line[x], level=(luma+128)>>8;
        int local=(int)((f->local[x]*scale+32768u)>>16);
        int difference=(int)luma-local;
        int detail=f->sharpen[((difference<0?-difference:difference)+32)>>6];
        if (difference<0) detail=-detail;
        int noise=sf_random(&seed);
        noise+=sf_random(&seed);
        noise+=sf_random(&seed)-24575;
        detail+=(noise*(int)f->texture[level]+32768)>>16;
        int spread=((s*2-mix)*top[x]+mix*bottom[x]+s)>>shift;
        int fringe=spread;
        if (spread && level>114) fringe-=(int)sf_light(p,level);
        unsigned halo=fringe>0 ? (fringe*f->halo_gain+2048)>>12 : 0;
        sf_map(f->lut,p,dst,detail,halo,f->mono);
    }
    f->seed=seed;
}

int film_row(void *work, const unsigned char *src, unsigned char *dst)
{
    if (!work || !dst || ((uintptr_t)work&3)) return -1;
    struct sf_ctx *f=sf_ctx_ptr(work);
    if (f->magic!=SF_MAGIC || f->next_out>=f->h ||
        ((src!=0)!=(f->next_in<f->h))) return -1;
    if (src)
    {
        sf_store(f,src);
        if (f->next_in<=f->delay) return 0;
    }
    sf_render(f,dst);
    return 1;
}
