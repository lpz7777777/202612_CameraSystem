/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef S39_BAND_H
#define S39_BAND_H
#define W39 5184u
#define H39 56u
#define Y39 (W39*H39*2u)
#define P39 (W39*8u*2u)
#define CAP39 409600u
#define C39 12
#define IN39 147456u
#define JPG39 112376u
#define G39 4096u
struct report39 {
    unsigned magic,seq,phase,fail,small,heap,minimum,available;
    unsigned before,acquired,released,after,owner,blocker,final,guard;
    unsigned attempts,callbacks,returned,done,decoded,graded,encoded,allocs;
    unsigned us[13],rc[13],length[12],color[10];
};
_Static_assert(sizeof(struct report39)==288,"bounded report ABI");
struct event39 {
    unsigned (*clock)(void);
    volatile unsigned status,us,seen;
};
struct addr39 {unsigned char *src,*dst; volatile unsigned len;};
struct ops39 {
    void *(*alloc)(unsigned,int);
    void (*delay)(unsigned);
    unsigned (*clock)(void);
    int (*safe)(void);
    unsigned *(*suite)(void *,unsigned);
    int (*read)(unsigned char *);
    void *(*lut)(unsigned,unsigned *);
    void (*drop)(void *);
    void (*dispose)(void *);
    unsigned (*small)(void),(*heap)(void);
};
struct session39 {
    struct report39 r; /* only this fixed prefix may be sent */
    struct ops39 api;
    struct addr39 slab[13];
    struct event39 evt[13];
    unsigned *suite;
    void *work;
    unsigned char *rgb;
};
#endif
