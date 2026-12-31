/* SPDX-License-Identifier: GPL-2.0-or-later
 * One RAM-only record per authorized SDK exposure. All rich snapshots
 * are taken in task context. Capture callbacks only read a byte count. */
#define H33_ITEM 0x81200533u
#define H34_ITEM 0x81200534u
#define P35_ITEM 0x81200535u
#define st35 (studio_tables->s35.report)
#define p35 (st35.pixels)
#define h33 (studio_tables->s35.report.phase)
#define h34 (studio_tables->s35.report.owners)
static int h34_enabled(void);
static volatile unsigned h33_armed;

/* 0 early idle, 1 most recent camera job outside a handoff,
 * 2 handoff, 3 Canon completion, 4 after publication, 5 idle, 6 live.
 * Only counts leave the device. A failed classification leaves valid=0.
 * Do not call from an IRQ, property callback, or allocation path. */
static void __attribute__((target("thumb"))) h34_mark(unsigned slot)
{
    if (!studio_tables || slot>=7) return;
    struct h34_point p={0};
    p.serial=lab_job_serial;
    p.file=get_shooting_card()?(unsigned)get_shooting_card()->file_number:0;
    p.ms=get_ms_clock();
    unsigned epoch=h33_armed;
    p.valid=studio_owned_stat(p.counters);
    unsigned counts=studio_cache_counts();
    unsigned key=cli();
    if (lab_job_serial==p.serial && epoch==h33_armed) {
        h34.p[slot]=p;
        p35.cache[slot]=counts;
        h34.mask|=1u<<slot;
    }
    sei(key);
}
static void __attribute__((target("thumb"))) h34_poll(void)
{
    if (!studio_tables || !h34_enabled() || lab_shooting || lens_info.job_state) return;
    if (!lab_job_serial && !h33_armed && !(h34.mask&1) && (unsigned)get_ms_clock()>5000u)
        h34_mark(0);
    if (lab_job_done && lab_job_done==lab_job_serial &&
        (!h33_armed || h33.serial!=lab_job_done) && !h33_armed && h34.p[1].serial!=lab_job_done)
        h34_mark(1);
}
static int __attribute__((target("thumb"))) h34_read(void *buf,unsigned off,unsigned len)
{
    if (!studio_tables || off || len!=sizeof(h34) || !h34_enabled()) return 0;
    h34_mark(6);
    unsigned key=cli();
    memcpy(buf,&h34,sizeof(h34));
    struct h34_trace *v=buf;
    v->magic=0x34344853u;
    v->seq=h33_armed;
    v->serial=h33.serial;
    v->before=h33.before;
    v->file=h33.file;
    sei(key);
    v->version=1; v->slots=7;
    return 1;
}
static void __attribute__((target("thumb"))) h33_mark(unsigned slot)
{
    unsigned seq=h33_armed;
    if (!seq || (h33.mask & (1u<<slot))) return;
    struct h33_point v;
    v.ms=get_ms_clock();
    if (!studio_heap_stat(v.data)) return;
    unsigned key=cli();
    if (seq==h33_armed && !(h33.mask & (1u<<slot))) {
        h33.p[slot]=v;
        h33.mask|=1u<<slot;
    }
    sei(key);
    if (slot==0 || slot==1 || slot==7 || slot==8)
        h34_mark(slot<2?2+slot:slot-3);
}
static void __attribute__((target("thumb"))) h33_start(unsigned seq)
{
    h33_armed=0;
    if (!studio_tables) return;
    h34.mask&=3;
    memset(p35.cache+2,0,5*sizeof(unsigned));
    memset(&h34.p[2],0,5*sizeof(h34.p[0]));
    memset(&h33,0,sizeof(h33));
    h33.magic=0x33334853u;
    h33.seq=seq;
    h33.serial=lab_job_serial+1;
    h33.before=get_shooting_card()?get_shooting_card()->file_number:0;
    h33_armed=seq;
    h33_mark(0);
}
static int __attribute__((target("thumb"))) h33_read(void *buf,unsigned off,unsigned len,unsigned seq)
{
    if (!studio_tables || off || len!=sizeof(h33) || !seq || seq!=h33_armed || h33.serial!=lab_job_done ||
        !get_shooting_card() || !h33.file || h33.file!=(unsigned)get_shooting_card()->file_number ||
        !(h33.mask & (1u<<7))) return 0;
    h33_mark(8);
    memcpy(buf,&h33,sizeof(h33));
    return h33_armed==seq && h33.serial==lab_job_done;
}

/* No UI, file I/O or callbacks. Compare the same fixed points after JPEG
 * decoding and before any film operation. First and second diagonal samples. */
static void __attribute__((target("thumb"),noinline)) s35_ref(unsigned y, const unsigned char *rgb)
{
    if (!studio_tables || !h33_armed || p35.seq!=h33_armed || h33.serial!=lab_job_done ||
        !h33.file || y<104u || y>=3456u) return;
    unsigned line=(y-104)/216u,sub=(y-104)-line*216;
    if (line>=16 || sub>1) return;
    for(unsigned x=0;x<8;x++)
        for(unsigned c=0;c<3;c++)
            p35.ref[sub][line*8+x][c]=rgb[3*(320+640*x+sub)+c];
    p35.refmask[sub]|=1u<<line;
}
