/* SPDX-License-Identifier: GPL-2.0-or-later
 * EOS 700D Studio S15. Fixed-point RGB scanline processor. No FIO, allocator
 * or global mutable data. The look is applied after JPEG decompression.
 */
#include <stdint.h>
#include "color.h"
#include "constants.h"
#include "resume.h"

#define SF_TILE 128
#define SF_TILES ((FILM_MAX_EDGE+SF_TILE-1)/SF_TILE)
#define SF_MAGIC 0x46313153u  /* S11F, little endian */
#define SF_SPAN 32           /* maximum vertical reach in source pixels */
#define SF_MIN(a,b) ((a)<(b)?(a):(b))
#define SF_MAX(a,b) ((a)>(b)?(a):(b))
#define SF_CLAMP(x,n) ((x)<0?0:((x)>=(n)?(n)-1:(x)))

/* Pointers are first to preserve natural alignment, including host tests. */
struct __attribute__((aligned(8))) sf_ctx {
    const uint16_t *lut;
    uint32_t *rgb;
    uint16_t *sharp_ring, *sources, *nearline, *farline, *tmp;
    uint16_t *halo[2], *texture, *grey;
    int16_t *sharpen;
    uint32_t *coord;
    uint32_t *accum, *vertical;
    uint16_t *local;
    unsigned magic, seed, halo_gain, mono, checksum;
    int w, h, step, bits, gw, gh, radius, near, far1, far2, reach, delay;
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
    int step=near>=8 ? 8 : near>=4 ? 4 : near>=2 ? 2 : 1;
    f->bits=step==8 ? 3:step==4 ? 2:step==2 ? 1:0;
    f->w=(int)w; f->h=(int)h;
    f->step=step;
    f->gw=(f->w+step-1)/step;
    f->gh=(f->h+step-1)/step;
    f->radius=SF_MAX(1,(int)((L+900)/1800));
    /* Halation alone is tiled. Every original pixel contributes to the
     * highlight map, and the final fringe is evaluated at full resolution. */
    f->near=1;
    f->far1=SF_MIN((far+step/2)/step, SF_SPAN/step);
    f->far2=SF_MIN(f->far1, SF_SPAN/step-f->far1);
    f->reach=SF_MAX(2*f->near,f->far1+f->far2);
    /* Interpolation needs both adjacent block centres. Keep an extra
     * source slot in case a short final block completes one row early. */
    f->delay=SF_MIN(f->h-1, f->reach*step + step-1 + step/2);
    unsigned small=f->gw, rows=2*f->reach+2;
    unsigned bytes=4u+2*SF_TILES+(unsigned)sizeof(*f)+2*w+8*small
        +2*((2*f->radius+3)*w+(rows+3)*small+2042+2048)
        +4*(w+2*f->radius)*(f->delay+1);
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
    f->checksum=sf_le32(b+16);
    f->next_in=f->next_out=0; f->halo_index=-1;
    f->rgb=(uint32_t *)(f+1);
    f->accum=f->rgb+(width+2*f->radius)*(f->delay+1);
    f->vertical=f->accum+f->gw;
    f->coord=f->vertical+f->gw;
    f->local=(uint16_t *)(f->coord+3*256);
    f->texture=f->local+width;
    f->sharpen=(int16_t *)(f->texture+256+1021);
    f->grey=f->texture+256+2042;
    f->sharp_ring=f->grey+256;
    /* One word per channel code: signed Q8.8 sub-cell correction in the
     * high half, nearest node contribution in the low half. R varies fastest.
     * The largest combined index is 35936, so the halves never carry.
     * Tri-X uses the original 30/60/10 density and diagonal tone curve. */
    for (int i=0;i<256;++i)
    {
        const uint16_t *diagonal=f->lut+3369*(i>>3);
        int t=(i&7)*32+(i>>3);
        f->grey[i]=(diagonal[0]*(255-t)+diagonal[3369]*t+127)/255;
        unsigned q=(i+4)>>3;
        uint32_t offset=(uint32_t)(((i<<8)-(int)q*2040)*b[26]/100)<<16;
        f->coord[i]=offset+q;
        f->coord[i+256]=offset+q*33;
        f->coord[i+512]=offset+q*1089;
    }
    /* Mono has no RGB cell coordinates. Reuse those 3072 bytes for the
     * exact 3:6:1 density lookup. For z=0..2555, floor(z*6554/65536)
     * equals floor(z/10), hence floor(floor(z/2)/5). */
    if (f->mono)
    {
        uint16_t *map=(uint16_t *)f->coord;
        for (unsigned i=0;i<1278;++i)
        {
            unsigned grey=f->grey[i/5];
            map[i]=grey-(grey>>8);
        }
    }
    for (int i=0;i<256;++i) f->texture[i]=sf_grain[i]*b[20];
    for (int i=0;i<1021;++i)
    {
        /* Pre-bias the common detail term for Q8 channel rounding. */
        int d=(sf_sharp[i]*sharp+2048)>>12;
        f->sharpen[i]=128+d;
        f->sharpen[-i]=128-d;
    }
    f->halo[0]=f->sharp_ring+(2*f->radius+1)*width;
    f->halo[1]=f->halo[0]+width;
    f->sources=f->halo[1]+width;
    f->nearline=f->sources+(2*f->reach+2)*f->gw;
    f->farline=f->nearline+f->gw;
    f->tmp=f->farline+f->gw;
    for (unsigned i=0;i<width;++i) f->local[i]=0;
    for (unsigned i=0;i<(2*f->radius+1)*width;++i) f->sharp_ring[i]=0;
    f->magic=SF_MAGIC;
    return 1;
}

unsigned film_context_bytes(void)
{
    return sizeof(struct sf_ctx);
}

int film_resume(void *work,unsigned bytes,const void *bin,unsigned len,
                unsigned id,unsigned width,unsigned height,const void *saved_ctx)
{
    uintptr_t a=(uintptr_t)work, s=(uintptr_t)saved_ctx;
    if (!s || ((a|s)&7) || (a<=s ? s-a<bytes : a-s<sizeof(struct sf_ctx))) return 0;
    if (!film_init(work,bytes,bin,len,id,width,height)) return 0;
    struct sf_ctx *f=(struct sf_ctx *)work;
    const struct sf_ctx *old=(const struct sf_ctx *)saved_ctx;
    f->magic=0;
    if (old->magic!=SF_MAGIC || old->checksum!=f->checksum ||
        old->w!=f->w || old->h!=f->h ||
        old->next_in<0 || old->next_in>f->h ||
        old->next_out<0 || old->next_out>old->next_in) return 0;
    int produced=SF_MAX(0,old->next_in-f->delay);
    int band=old->next_out ? SF_MIN(f->gh-1,(old->next_out-1+f->step/2)>>f->bits) : -1;
    if (old->halo_index!=band || old->next_out<produced ||
        (old->next_in<f->h && old->next_out!=produced)) return 0;
    /* Never adopt the previous LUT or scratch addresses. The caller will
     * copy the separately saved ring buffers after this initializer. */
    f->seed=old->seed;
    f->next_in=old->next_in;
    f->next_out=old->next_out;
    f->halo_index=old->halo_index;
    f->magic=SF_MAGIC;
    return 1;
}

/* Rounded Rec.709 luma shares a word with the unmodified RGB bytes.
 * Sharpness, highlights and noise use the pre-grade brightness. */
static __attribute__((always_inline)) inline unsigned sf_y(const uint8_t *p)
{
    return (218u*p[0]+732u*p[1]+74u*p[2]+512)>>10;
}
static __attribute__((always_inline)) inline unsigned sf_light(const uint8_t *p, unsigned y)
{
    unsigned peak=SF_MAX(p[0],SF_MAX(p[1],p[2]));
    return (sf_peak[peak]*sf_luma[y]+2048)>>12;
}

static __attribute__((noinline)) void sf_store(struct sf_ctx *f, const uint8_t *src)
{
    int y=f->next_in++, w=f->w, s=f->step;
    int r=f->radius;
    uint32_t *first=f->rgb+(y%(f->delay+1))*(w+2*r)+r;
    uint32_t *row=first;
    int j=y&(s-1), block=y>>f->bits;
    int i=0;
    /* A constant eight-sample group trims pointer bookkeeping for full
     * 700D frames. The edge path still handles incomplete final groups.
     * sf_luma[0..115] is zero in the pinned S11 constants. */
    if (s==8)
    {
        for (;i<w/8;++i)
        {
            unsigned sum=j ? f->accum[i] : 0;
            #pragma GCC unroll 2
            for (int k=0;k<8;++k)
            {
                unsigned level=sf_y(src);
                if (level>=116) sum+=sf_light(src,level);
                *row++=src[0]|src[1]<<8|src[2]<<16|level<<24;
                src+=3;
            }
            f->accum[i]=sum;
        }
    }
    else for (int end=w>>f->bits;i<end;++i)
    {
        unsigned sum=j ? f->accum[i] : 0;
        #pragma GCC unroll 1
        for (int k=0;k<s;++k)
        {
            unsigned level=sf_y(src);
            if (level>=116) sum+=sf_light(src,level);
            *row++=src[0]|src[1]<<8|src[2]<<16|level<<24;
            src+=3;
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
                unsigned level=sf_y(src);
                value=sf_light(src,level);
                *row++=src[0]|src[1]<<8|src[2]<<16|level<<24;
                src+=3;
            }
            sum+=value;
        }
        f->accum[i]=sum;
    }
    for (int k=1;k<=r;++k) first[-k]=first[0],row[k-1]=row[-1];
    if (j==s-1 || y==f->h-1)
    {
        uint16_t *out=f->sources+(block%(2*f->reach+2))*f->gw;
        unsigned scale=(1u<<18)/((j+1)*s);
        for (int i=0;i<f->gw;++i)
            out[i]=(uint16_t)((f->accum[i]*scale+(1u<<17))>>18);
    }
}

/* Horizontally clamped box with Q12 values. */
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
        int i=u>>f->bits;
        int t=s==1?2:2*(u&(s-1))+1;
        int value=(2*s-t)*f->tmp[SF_MAX(0,i-1)]+t*f->tmp[SF_MIN(f->gw-1,i)];
        out[x]=(uint16_t)((value+s)>>(1+f->bits));
    }
    /* Bilinear upsampling cannot exceed either adjacent source sample.
     * Track a conservative one-cell border for every tile. If neither
     * band can reach half a Q12 gain step, its exact contribution is zero. */
    uint8_t *active=(uint8_t *)(f->tmp+f->gw)+(y&1)*SF_TILES;
    int cells=SF_TILE>>f->bits;
    for (int i=0,x=0;x<f->gw;++i,x+=cells)
    {
        unsigned any=0;
        int end=SF_MIN(x+cells,f->gw-1);
        for (int j=SF_MAX(0,x-1);j<=end;++j) any|=f->tmp[j];
        active[i]=(any*f->halo_gain>=2048);
    }
    f->halo_index=y;
}

/* Full-resolution rolling box for unsharp mask, with replicated borders. */
static void sf_sharp_push(struct sf_ctx *f, int y)
{
    int r=f->radius, n=2*r+1, w=f->w;
    const uint32_t *src=f->rgb+(SF_CLAMP(y,f->h)%(f->delay+1))*(w+2*r);
    uint16_t *slot=f->sharp_ring+((y+r)%n)*w;
    uint16_t *local=f->local;
    unsigned sum=0;
    for (int i=0;i<n-1;++i) sum+=src[i]>>24;
    int x=0;
    if (!(w&1))
    {
        /* Even widths align both arrays and all slots to 32 bits. Each
         * sum stays below 50*255, and local already includes the outgoing
         * slot. Packed lanes neither borrow nor carry across bit 16. */
        typedef uint32_t __attribute__((may_alias)) sf_pair;
        sf_pair *acc=(sf_pair *)local, *previous=(sf_pair *)slot;
        for (;x<w;x+=2)
        {
            sum+=src[x+n-1]>>24;
            unsigned pair=sum;
            sum-=src[x]>>24;
            sum+=src[x+n]>>24;
            pair|=sum<<16;
            sum-=src[x+1]>>24;
            acc[x>>1]=acc[x>>1]+pair-previous[x>>1];
            previous[x>>1]=pair;
        }
        return;
    }
    for (;x<w;++x)
    {
        sum+=src[x+n-1]>>24;
        local[x]+=sum-slot[x];
        slot[x]=(uint16_t)sum;
        sum-=src[x]>>24;
    }
}

static __attribute__((always_inline)) inline int sf_random(uint32_t *seed)
{
    *seed=(*seed)*1664525u+1013904223u;
    return (int)(*seed>>18);
}

static __attribute__((always_inline)) inline uint8_t sf_channel(
    unsigned sample, int offset, int detail, int gain)
{
    /* Local first-order interpolation around the closest 3D LUT node.
     * The correction slope is the recipe saturation. Suppress the offset
     * at clipped endpoints. Grain, sharpening and glow remain independent. */
    int mapped=(int)sample-(int)(sample>>8);
    if (sample && sample<65535) mapped+=offset;
    int value=mapped+detail+(((65280-mapped)*gain+2048)>>12);
#if defined(__arm__) && !defined(__thumb__)
    /* ARMv5TE has conditional moves but lacks USAT. Out of range,
     * use the inverted sign mask so that the next byte is 0 or 255. */
    __asm__("cmp %0, #65536\n\tmvncs %0, %0, asr #31" : "+r"(value) : : "cc");
#else
    if ((unsigned)value>=65536u) return (uint8_t)~(value>>31);
#endif
    return (uint8_t)(value>>8);
}

/* Short tiles keep the working set and register pressure low on ARM946.
 * Inputs, scratch and output are disjoint. Preserve the S12 PRNG sequence. */

static __attribute__((noinline)) uint32_t sf_detail(const struct sf_ctx *f, const uint8_t *src,
                       const uint16_t *local, int *detail, int count, unsigned scale, uint32_t seed)
{
    const int16_t *sharpen=f->sharpen;
    const uint16_t *texture=f->texture;
    for (int x=0;x<count;++x)
    {
        unsigned level=src[x*4+3];
        /* S12 used (level*256 - ((A+2048)>>12) + 32)>>6.
         * Fold the two roundings exactly with 2048 + 31*4096. */
        int difference=(int)(level<<2)-(int)((local[x]*scale+129024u)>>18);
        /* Keep the three LCG samples and their order. Subtract the bias
         * as a separate expression so ARM folds each shift into an ADD. */
        int noise=sf_random(&seed);
        noise+=sf_random(&seed);
        noise+=sf_random(&seed);
        noise-=24575;
        detail[x]=sharpen[difference]+((noise*(int)texture[level]+32768)>>16);
    }
    return seed;
}
static __attribute__((noinline)) void sf_mix(const uint16_t *a,const uint16_t *b,
                 int *spreads,int count,int u,int v,int s,int shift)
{
    #pragma GCC unroll 4
    for (int i=0;i<count;++i)
        spreads[i]=(a[i]*u+b[i]*v+s)>>shift;
}
#if defined(__arm__) && !defined(__thumb__)
#include "tint.inc"
#endif
static __attribute__((noinline)) void sf_tint(const struct sf_ctx *f, const uint8_t *restrict src,
                 uint8_t *restrict dst, const int *details, const int *spreads, int count)
{
    if (f->mono)
    {
        for (int i=0;i<count;++i,src+=4,dst+=3)
        {
            unsigned z=3*src[0]+6*src[1]+src[2]+5;
            int mapped=((const uint16_t *)f->coord)[z>>1];
            int value=mapped+details[i];
            int fringe=spreads[i];
            if (fringe)
            {
                fringe-=(int)sf_light(src,src[3]);
                if (fringe>0)
                {
                    int halo=(fringe*f->halo_gain+2048)>>12;
                    value+=((65280-mapped)*halo+2048)>>12;
                }
            }
            if ((unsigned)value>=65536u) value=~(value>>31);
            dst[0]=dst[1]=dst[2]=(uint8_t)((unsigned)value>>8);
        }
        return;
    }
#if defined(__arm__) && !defined(__thumb__)
    sf_color_arm(src,dst,details,spreads,count,f->coord,f->lut,
                 f->halo_gain,sf_peak,sf_luma);
#else
    const uint32_t *red=f->coord,*green=red+256,*blue=green+256;
    const uint16_t *lut=f->lut;

    unsigned gain=f->halo_gain;
    for (int i=0;i<count;++i,src+=4,dst+=3)
    {
        const unsigned r=red[src[0]],g=green[src[1]],b=blue[src[2]];
        const uint16_t *p=lut+3*((r+g+b)&65535);
        int detail=details[i];
        if (spreads[i])
        {
            int fringe=spreads[i];
            if (src[3]>=116) fringe-=(int)sf_light(src,src[3]);
            if (fringe>0)
            {
                unsigned halo=(fringe*gain+2048)>>12;
                dst[0]=sf_channel(p[0],((int32_t)r>>16),detail,halo);
                dst[1]=sf_channel(p[1],((int32_t)g>>16),detail,(halo*1229+2048)>>12);
                dst[2]=sf_channel(p[2],((int32_t)b>>16),detail,(halo*532+2048)>>12);
                continue;
            }
        }
        dst[0]=sf_channel(p[0],((int32_t)r>>16),detail,0);
        dst[1]=sf_channel(p[1],((int32_t)g>>16),detail,0);
        dst[2]=sf_channel(p[2],((int32_t)b>>16),detail,0);
    }
#endif
}
static void sf_render(struct sf_ctx *f, uint8_t *dst)
{
    int y=f->next_out++, s=f->step, r=f->radius;
    int u=y+s/2, i=u>>f->bits;
    int mix=s==1?2:2*(u&(s-1))+1;
    int shift=f->bits+1;
    int hi=SF_MIN(f->gh-1,i), lo=SF_MAX(0,i-1);
    if (hi>f->halo_index) sf_halo_line(f,hi);
    if (!y) for (int j=-r;j<r;++j) sf_sharp_push(f,j);
    sf_sharp_push(f,y+r);
    const uint8_t *p=(const uint8_t *)(f->rgb+(y%(f->delay+1))*(f->w+2*r)+r);
    const uint16_t *top=f->halo[lo&1], *bottom=f->halo[hi&1];
    unsigned n=2*r+1;
    unsigned scale=((1u<<20)+n*n/2)/(n*n);
    uint32_t seed=f->seed;
    int detail[SF_TILE], spread[SF_TILE];
    static const int dark[SF_TILE]={0};
    const uint8_t *active=(const uint8_t *)(f->tmp+f->gw);
    const uint8_t *upper=active+(lo&1)*SF_TILES, *lower=active+(hi&1)*SF_TILES;
    for (int x=0;x<f->w;x+=SF_TILE)
    {
        int count=SF_MIN(f->w-x,SF_TILE);
        seed=sf_detail(f,p+4*x,f->local+x,detail,count,scale,seed);
        unsigned lit=upper[x/SF_TILE]|lower[x/SF_TILE];
        if (lit) sf_mix(top+x,bottom+x,spread,count,s*2-mix,mix,s,shift);
        sf_tint(f,p+4*x,dst+3*x,detail,lit?spread:dark,count);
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
