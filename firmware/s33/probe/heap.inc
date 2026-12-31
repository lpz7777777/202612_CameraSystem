/* SPDX-License-Identifier: GPL-2.0-or-later
 * One RAM-only record per authorized SDK exposure. All rich snapshots
 * are taken in task context. Capture callbacks only read a byte count. */
#define H33_ITEM 0x81200533u
struct h33_point { unsigned ms, data[6]; };
struct h33_trace {
    unsigned magic, seq, before, serial, start_free, end_free, mask, file;
    struct h33_point p[9];
};
static struct h33_trace h33;
static volatile unsigned h33_armed;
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
}
static void __attribute__((target("thumb"))) h33_start(unsigned seq)
{
    h33_armed=0;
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
    if (off || len!=sizeof(h33) || !seq || seq!=h33_armed || h33.serial!=lab_job_done ||
        !get_shooting_card() || !h33.file || h33.file!=(unsigned)get_shooting_card()->file_number ||
        !(h33.mask & (1u<<7))) return 0;
    h33_mark(8);
    memcpy(buf,&h33,sizeof(h33));
    return h33_armed==seq && h33.serial==lab_job_done;
}
