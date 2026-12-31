/* SPDX-License-Identifier: GPL-2.0-or-later
 * Strict EOS 700D CR2 v2 layout. These offsets apply only to the original
 * full-resolution single-strip files observed on this camera. No pointer
 * into a buffer is ever computed from an untrusted on-disk offset.
 * Pass separate buffers with their actual read counts. Check each stream's
 * SOF and EOI separately before publishing a new file.
 */
#ifndef STUDIO_CR2_LAYOUT_H
#define STUDIO_CR2_LAYOUT_H

struct cr_layout {
    unsigned pos_field, len_field, old_pos, old_len, raw_pos, raw_len;
};

static inline unsigned cr_lay_u16(const unsigned char *p)
{
    return (unsigned)p[0] | ((unsigned)p[1]<<8);
}

static inline unsigned cr_lay_u32(const unsigned char *p)
{
    return cr_lay_u16(p) | (cr_lay_u16(p+2)<<16);
}

static inline void cr_put32(unsigned char *p, unsigned value)
{
    for (unsigned i=0;i<4;i++) p[i]=(unsigned char)(value>>(8*i));
}

static inline int cr_lay_eq(const unsigned char *a,const void *other,unsigned n)
{
    const unsigned char *b=(const unsigned char *)other;
    for (unsigned i=0;i<n;i++) if (a[i]!=b[i]) return 0;
    return 1;
}

/* The 14-bit lossless JPEG is split into two 2640-wide slices. Its SOF
 * has two components per group and its encoded line count is 3528. */
static inline int cr_raw_sof(const unsigned char *p,unsigned n)
{
    static const unsigned char frame[]={
        0xff,0xc3,0,14,14,0x0d,0xc8,0x0a,0x50,2,1,0x11,0,2,0x11,0,
        0xff,0xda,0,10,2,1,0,2,0x10,1,0,0
    };
    return p && n>=98 && cr_lay_eq(p,"\xff\xd8\xff\xc4\x00\x42",6) &&
           cr_lay_eq(p+70,frame,sizeof(frame));
}

/* Only for the *old* embedded main image. Studio JPEG tables can differ. */
static inline int cr_preview_sof(const unsigned char *p,unsigned n)
{
    static const unsigned char frame[]={
        0xff,0xc0,0,17,8,0x0d,0x80,0x14,0x40,3,1,0x21,0,2,0x11,1,3,0x11,1
    };
    return p && n>=155 && cr_lay_eq(p,"\xff\xd8\xff\xdb\x00\x84",6) &&
           cr_lay_eq(p+136,frame,sizeof(frame));
}

/* The fixed directory schema checks ordering, duplicates, types, counts,
 * pointers and all constant strip metadata. Variable fields are validated
 * separately. The two ASCII slots use a count of zero here as a wildcard. */
struct cr_lay_tag {
    unsigned short tag,kind;
    unsigned count,value;
};

static inline int cr_lay_dir(const unsigned char *p, const struct cr_lay_tag *t,
                             unsigned count, unsigned next)
{
    if (cr_lay_u16(p)!=count) return 0;
    p+=2;
    for (unsigned i=0;i<count;i++,p+=12)
    {
        if (cr_lay_u16(p)!=t[i].tag || cr_lay_u16(p+2)!=t[i].kind ||
            (t[i].count && cr_lay_u32(p+4)!=t[i].count) ||
            (t[i].value!=~0u && cr_lay_u32(p+8)!=t[i].value)) return 0;
    }
    return cr_lay_u32(p)==next;
}

static inline int cr_lay_ascii(const unsigned char *head,unsigned pos,unsigned slot)
{
    unsigned size=cr_lay_u32(head+pos+4);
    if (!size || size>64) return 0;
    if (size<=4) return head[pos+8+size-1]==0;
    return cr_lay_u32(head+pos+8)==slot && !head[slot+size-1];
}

/* Require canonical camera metadata without accepting arbitrary TIFF
 * rewrites. The same structural template was observed on 1.1.3 and 1.1.5.
 * Pair matching, below, is limited to 1.1.5. */
static inline int cr_lay_exif(const unsigned char *h)
{
    return cr_lay_eq(h+238,"\x08\0\x08\0\x08\0",6) &&
           cr_lay_eq(h+244,"Canon\0Canon EOS 700D",21) &&
           cr_lay_ascii(h,174,318) && cr_lay_ascii(h,198,382) &&
           cr_lay_u16(h+446)==38 && cr_lay_u16(h+996)==42 &&
           cr_lay_u32(h+532)==0x00029003 && cr_lay_u32(h+536)==20 &&
           cr_lay_u32(h+540)==924 && cr_lay_u32(h+676)==0x00029291 &&
           cr_lay_u32(h+680)==3 && cr_lay_u32(h+640)==0x0007927c &&
           cr_lay_u32(h+644)==68300 && cr_lay_u32(h+648)==996 &&
           cr_lay_u32(h+1058)==0x00020007 && cr_lay_u32(h+1062)==24 &&
           cr_lay_u32(h+1066)==1720 && cr_lay_u32(h+1082)==0x0007000d &&
           cr_lay_u32(h+1086)==1536 && cr_lay_u32(h+1090)==1776 &&
           cr_lay_u32(h+1094)==0x00040010 && cr_lay_u32(h+1098)==1 &&
           cr_lay_u32(h+1102)==0x80000326u &&
           cr_lay_eq(h+1720,"Firmware Version 1.1.",21) &&
           (h[1741]=='3' || h[1741]=='5') && !h[1742] &&
           cr_lay_eq(h+298,h+924,20) && !h[943] && !h[686];
}

/* Paired camera JPEG uses Exif in the first APP1 at absolute offset 12.
 * Compare DateTimeOriginal, SubSecTimeOriginal and the entire 1536-byte
 * MakerNote CameraInfo. Time to the second alone collides during bursts.
 * Return false on any unsupported layout. No metadata is logged. */
static inline int cr_pair_matches(const unsigned char *cr,unsigned cn,
                                  const unsigned char *jpg,unsigned jn)
{
    if (!cr || !jpg || cn<3312 || jn<3214 || !cr_lay_exif(cr) || cr[1741]!='5')
        return 0;
    return cr_lay_eq(jpg,"\xff\xd8\xff\xe1",4) &&
           ((unsigned)jpg[4]*256+jpg[5])>=3210 &&
           cr_lay_eq(jpg+6,"Exif\0\0II\x2a\0\x08\0\0\0",14) &&
           cr_lay_u16(jpg+20)==12 && cr_lay_u32(jpg+34)==0x00020110 &&
           cr_lay_u32(jpg+38)==15 && cr_lay_u32(jpg+42)==164 &&
           cr_lay_eq(cr+250,jpg+176,15) && cr_lay_u32(jpg+142)==0x00048769 &&
           cr_lay_u32(jpg+150)==360 && cr_lay_u16(jpg+372)==38 &&
           cr_lay_u32(jpg+458)==0x00029003 && cr_lay_u32(jpg+462)==20 &&
           cr_lay_u32(jpg+466)==838 && cr_lay_u32(jpg+602)==0x00029291 &&
           cr_lay_u32(jpg+606)==3 && cr_lay_u32(jpg+566)==0x0007927c &&
           cr_lay_u32(jpg+570)==7856 && cr_lay_u32(jpg+574)==910 &&
           cr_lay_u16(jpg+922)==40 && cr_lay_u32(jpg+984)==0x00020007 &&
           cr_lay_u32(jpg+988)==24 && cr_lay_u32(jpg+992)==1610 &&
           cr_lay_u32(jpg+1008)==0x0007000d && cr_lay_u32(jpg+1012)==1536 &&
           cr_lay_u32(jpg+1016)==1666 && cr_lay_u32(jpg+1020)==0x00040010 &&
           cr_lay_u32(jpg+1028)==0x80000326u &&
           cr_lay_eq(cr+1720,jpg+1622,24) && cr_lay_eq(cr+924,jpg+850,20) &&
           cr_lay_eq(cr+684,jpg+610,3) && cr_lay_eq(cr+1776,jpg+1678,1536);
}

/* head starts at file offset 0. window starts at file offset 69632.
 * Each window fits into one 4096-byte I/O operation. */
static inline int cr_parse_split(const unsigned char *head,unsigned first_n,
                                 const unsigned char *window,unsigned window_n,
                                 unsigned filesize,struct cr_layout *out)
{
    static const struct cr_lay_tag main_tags[]={
        {0x100,3,1,5184},{0x101,3,1,3456},{0x102,3,3,238},{0x103,3,1,6},
        {0x10f,2,6,244},{0x110,2,15,250},{0x111,4,1,~0u},{0x112,3,1,~0u},
        {0x117,4,1,~0u},{0x11a,5,1,282},{0x11b,5,1,290},{0x128,3,1,2},
        {0x132,2,20,298},{0x13b,2,0,~0u},{0x2bc,1,8192,71892},
        {0x8298,2,0,~0u},{0x8769,4,1,446},{0x8825,4,1,69788}
    };
    static const struct cr_lay_tag thumb_tags[]={{0x201,4,1,80084},{0x202,4,1,~0u}};
    static const struct cr_lay_tag rgb_tags[]={
        {0x100,3,1,660},{0x101,3,1,441},{0x102,3,3,71774},{0x103,3,1,1},
        {0x106,3,1,2},{0x111,4,1,~0u},{0x115,3,1,3},{0x116,3,1,441},
        {0x117,4,1,1746360},{0x11c,3,1,1},{0xc5d9,4,1,2},{0xc6c5,4,1,3},
        {0xc6dc,4,4,71780}
    };
    static const struct cr_lay_tag raw_tags[]={
        {0x103,3,1,6},{0x111,4,1,~0u},{0x117,4,1,~0u},{0xc5d8,4,1,1},
        {0xc5e0,4,1,1},{0xc640,3,3,71886},{0xc6c5,4,1,1}
    };
    if (!head || !window || !out || first_n<3312 || window_n<71892u-69632u ||
        filesize<80084u || filesize>64u*1024*1024) return 0;
    const unsigned char *t=window+(71582-69632);
    if (cr_lay_u32(head)!=0x002a4949u || cr_lay_u32(head+4)!=16 ||
        cr_lay_u32(head+8)!=0x00025243u || cr_lay_u32(head+12)!=71796 ||
        !cr_lay_dir(head+16,main_tags,18,71582) ||
        !cr_lay_dir(t,thumb_tags,2,71612) ||
        !cr_lay_dir(t+30,rgb_tags,13,71796) ||
        !cr_lay_dir(t+214,raw_tags,7,0) || !cr_lay_exif(head) ||
        !cr_lay_eq(t+192,"\x10\0\x10\0\x10\0",6) ||
        !cr_lay_eq(t+304,"\x01\0\x50\x0a\x50\x0a",6)) return 0;
    unsigned orientation=cr_lay_u32(head+110);
    if (orientation!=1 && orientation!=3 && orientation!=6 && orientation!=8) return 0;
    unsigned thumb=cr_lay_u32(t+22), old=cr_lay_u32(head+98), len=cr_lay_u32(head+122);
    unsigned rgb=cr_lay_u32(t+100), raw=cr_lay_u32(t+236), bytes=cr_lay_u32(t+248);
    /* The inequalities bound all additions below. Require exactly the camera
     * alignment gaps and RAW ending at EOF. This also rejects a prior append
     * whose directory was not yet updated. */
    if (thumb<512 || thumb>65535 || old!=((80084u+thumb+3u)&~3u) ||
        len<65536 || len>filesize || rgb!=((old+len+3u)&~3u) ||
        raw!=rgb+1746360u || raw>=filesize || bytes<1024u*1024 ||
        bytes!=filesize-raw) return 0;
    out->pos_field=98; out->len_field=122;
    out->old_pos=old; out->old_len=len;
    out->raw_pos=raw; out->raw_len=bytes;
    return 1;
}

static inline int cr_parse(const unsigned char *head,unsigned n,unsigned filesize,
                           struct cr_layout *out)
{
    return head && n>=71892u &&
           cr_parse_split(head,n,head+69632,n-69632u,filesize,out);
}
#endif
