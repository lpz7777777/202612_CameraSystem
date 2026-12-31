/* SPDX-License-Identifier: GPL-2.0-or-later
 * Convert independent Q95 700D strips to one continuous baseline scan.
 * Preserve AC and all inner DC codes verbatim. No IDCT, DCT or frame buffer.
 * Fixed tables are generated from the trusted Studio profile by tables.py.
 */
#include "stitch.h"
#include "profile.h"

enum { WIDTH = 5184, HEIGHT = 3456, ACTIVE = 1, DONE = 2, FAIL = 3 };
struct reader {
    const unsigned char *p, *end;
    unsigned word, available, pending;
};

unsigned st_size(void) { return sizeof(struct stitch); }

static int flush(struct stitch *s)
{
    if (s->pos && !s->sink(s->opaque, s->buffer, s->pos)) return 0;
    s->pos = 0;
    return 1;
}

static inline int byte(struct stitch *s, unsigned x)
{
    s->buffer[s->pos++] = (unsigned char)x;
    return s->pos != sizeof(s->buffer) || flush(s);
}

/* At most 23 input bits and seven carry bits at a time. Re-escape FF
 * because stripping the per-band fill may change every byte boundary. */
static int put(struct stitch *s, unsigned x, unsigned n)
{
    unsigned word = (s->word << n) | (x & ((1u << n)-1u));
    n += s->bits;
    while (n >= 8) {
        n -= 8;
        unsigned b = (word >> n) & 255;
        if (!byte(s, b) || (b == 255 && !byte(s, 0))) return 0;
    }
    s->word = word;
    s->bits = n;
    return 1;
}

static inline int drain(struct reader *r, struct stitch *s)
{
    unsigned used = r->pending - r->available;
    r->pending = r->available;
    return !used || !s || put(s, r->word >> r->available, used);
}

/* pending includes consumed but not yet transferred bits. A null output
 * here discards only the DC bits we are about to replace. */
static int refill(struct reader *r, struct stitch *s)
{
    if (!drain(r, s)) return 0;
    while (r->available < 16 && r->p < r->end) {
        unsigned b = *r->p++;
        if (b == 255 && (r->p == r->end || *r->p++ != 0)) return 0;
        r->word = (r->word << 8) | b;
        r->available += 8;
    }
    r->pending = r->available;
    return 1;
}

/* The second lookup is needed only for long prefixes. Padding the lookup
 * with ones is harmless at end of input: a code cannot consume absent bits. */
static inline unsigned lookup(struct reader *r, struct stitch *s, const unsigned short *table)
{
    if (r->available < 16 && !refill(r,s)) return 0;
    unsigned left = r->available;
    unsigned w = left >= 16 ? r->word >> (left-16) : ~((~r->word) << (16-left));
    unsigned v = table[(w >> 8) & 255];
    if (v & 32768) v = table[(v - 32768) + (w & 255)];
    if (!v || (v & 31) > left) return 0;
    r->available -= v & 31;
    unsigned n = (v >> 5) & 15;
    if (n > r->available && (!refill(r,s) || n > r->available)) return 0;
    r->available -= n;
    return v;
}

static int block(struct reader *r, struct stitch *s, int *predictor, unsigned component, int first)
{
    if (first && !drain(r,s)) return 0;
    unsigned tag = lookup(r, first ? (struct stitch *)0 : s, component ? dc : dy);
    if (!tag) return 0;
    unsigned n = tag >> 5;
    unsigned mag = (r->word >> r->available) & ((1u << n)-1);
    int diff = (int)mag;
    if (n && mag < (1u << (n-1))) diff -= (int)((1u << n)-1);
    *predictor += diff;
    if (*predictor < -1024 || *predictor > 1023) return 0;
    if (first) {
        r->pending = r->available;
        int delta = *predictor - s->dc[component];
        unsigned a = (unsigned)(delta < 0 ? -delta : delta);
        unsigned size = 0;
        while (a) { a >>= 1; size++; }
        if (size > 11) return 0;
        unsigned code = (component ? put_dc : put_dy)[size];
        if (!put(s, code >> 5, code & 31) ||
            !put(s, (unsigned)(delta < 0 ? delta-1 : delta), size)) return 0;
    }
    unsigned k = 1;
    const unsigned short *table = component ? ac : ay;
    while (k < 64) {
        unsigned symbol = lookup(r,s,table);
        if (!symbol) return 0;
        unsigned advance = symbol >> 9;
        if (!advance) return 1;   /* EOB */
        k += advance;             /* 16 for ZRL */
    }
    return k == 64;
}

/* Separable (7,7) coefficient, with the same fixed-point factors and two
 * rounding steps as IJG 10 ISLOW (see its jfdctint.c). Signed right shift
 * is arithmetic on both compilers used in this experiment. */
static int high7(const int *p)
{
    return 2260*(p[0]-p[7]) - 6436*(p[1]-p[6]) +
           9633*(p[2]-p[5]) - 11363*(p[3]-p[4]);
}

static int tail(const unsigned char *last, int *pred)
{
    int sums[3]={-8192,-8192,-8192};
    int col[8];
    for (unsigned y=0;y<8;y++) {
        int cr[8];
        for (unsigned x=0;x<8;x++,last+=4) {
            sums[1]+=last[0];
            sums[2]+=last[2];
            cr[x]=last[2];
            /* The second luminance block is the final predictor. */
            if (x>=4) sums[0]+=last[1]+last[3];
        }
        col[y]=(high7(cr)+1024)>>11;
    }
    /* Q95 has DC divisors 8*2 on all three components, Cr[7,7] = 8*10. */
    for (unsigned i=0;i<3;i++)
        pred[i]=sums[i]<0 ? -((-sums[i]+8)>>4) : ((sums[i]+8)>>4);
    int high=(high7(col)+16384)>>15;
    return high>-40 && high<40;
}

/* In our profile, a zero quantized final Cr coefficient implies a final
 * EOB=00. The trailing ones are then exactly the fill, never data. */
static int fill_count(const unsigned char *end)
{
    unsigned b=end[-1], n=0;
    if (b==255) return -1;
    while (b&1) { n++; b>>=1; }
    if (n==7) {
        if ((end[-2]&1) || (!end[-2] && end[-3]==255)) return -1;
    } else if (b&2) return -1;
    return (int)n;
}

static int copy_remaining(struct reader *r, struct stitch *s, unsigned fill)
{
    if (!drain(r,s) || !put(s,r->word,r->available)) return 0;
    unsigned word=s->word;
    const unsigned char *stop=r->end-1;
    if (r->p>=stop) return 0;
    while (r->p<stop) {
        unsigned b=*r->p++;
        if (b==255 && (r->p==stop || *r->p++!=0)) return 0;
        word=(word<<8)|b;
        unsigned out=(word>>s->bits)&255;
        if (!byte(s,out) || (out==255 && !byte(s,0))) return 0;
    }
    s->word=word;
    return put(s,*stop>>fill,8-fill);
}

static int strip(struct stitch *s, const unsigned char *src, unsigned len, const unsigned char *last)
{
    /* Constrain both geometry and the complete marker layout. Refuse new
     * tables, metadata, extra scans, RSTs, and noncanonical header packaging. */
    if (!src || len <= 8+sizeof(header) || len > 4194304 ||
        src[0]!=255 || src[1]!=216 || src[len-2]!=255 || src[len-1]!=217) return 0;
    for (unsigned i=0; i<sizeof(header); i++) {
        unsigned expected = i==AT_HEIGHT ? 0 : i==AT_HEIGHT+1 ? s->rows : header[i];
        if (src[i+2]!=expected) return 0;
    }
    struct reader r = {src+2+sizeof(header), src+len-2, 0,0,0};
    int pred[3] = {0,0,0};
    unsigned mcus = (WIDTH/16)*(s->rows/8);
    for (unsigned j=0; j<mcus; j++) {
        if (!block(&r,s,pred,0,!j) || !block(&r,s,pred,0,0) ||
            !block(&r,s,pred+1,1,!j) || !block(&r,s,pred+2,2,!j)) return 0;
        if (!j && last) {
            int fill=fill_count(r.end);
            if (fill>=0 && tail(last,s->dc))
                return copy_remaining(&r,s,(unsigned)fill) ? 2 : 0;
        }
    }
    if (r.p != r.end || r.available >= 8 ||
        ((~r.word) & ((1u << r.available)-1)) || !drain(&r,s)) return 0;
    for (unsigned i=0;i<3;i++) s->dc[i]=pred[i];
    return 1;
}

int st_start(struct stitch *s, unsigned rows, st_sink sink, void *opaque)
{
    if (!s) return 0;
    s->state = FAIL;
    if (!sink || (rows!=8 && rows!=16 && rows!=32 && rows!=64)) return 0;
    s->sink=sink;
    s->opaque=opaque;
    s->rows=rows;
    s->next=s->word=s->bits=s->pos=0;
    s->dc[0]=s->dc[1]=s->dc[2]=0;
    if (!sink(opaque,header,sizeof(header))) return 0;
    s->state=ACTIVE;
    return 1;
}

int st_band_trusted(struct stitch *s, unsigned number, const unsigned char *src,
                    unsigned len, const unsigned char last[256])
{
    if (!s || s->state!=ACTIVE) return 0;
    s->state=FAIL;
    if (number!=s->next || s->next*s->rows>=HEIGHT) return 0;
    int result=strip(s,src,len,last);
    if (!result) return 0;
    s->next++;
    s->state=ACTIVE;
    return result;
}

int st_band(struct stitch *s, unsigned number, const unsigned char *src, unsigned len)
{
    return st_band_trusted(s,number,src,len,0);
}

int st_finish(struct stitch *s)
{
    if (!s || s->state!=ACTIVE) return 0;
    s->state=FAIL;
    if (s->next*s->rows!=HEIGHT || !put(s,255,(8-s->bits)&7) ||
        !byte(s,255) || !byte(s,217) || !flush(s)) return 0;
    s->state=DONE;
    return 1;
}
