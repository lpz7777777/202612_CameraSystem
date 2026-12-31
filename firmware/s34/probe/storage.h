/* SPDX-License-Identifier: GPL-2.0-or-later
 * Private, boot lifetime. Neither the timer nor a property callback allocates.
 * Place the reports in the checked ML tables, outside the native small pool. */
#ifndef STUDIO_S34_STORE
#define STUDIO_S34_STORE
#define D5_ROWS 56u
struct d5_row {
    unsigned tick, count, state, route;
    unsigned rn, rb, ra, wn, wb, wa;
    unsigned rflags,wflags,last7;
};
struct d5_detail {
    unsigned channel,tick,flags,off[5];
};
struct d5_log {
    unsigned magic,seq,period,reason;
    unsigned ticks,clock,unstable,odd;
    unsigned rd13,wr20,rd25,wr18;
    unsigned rows,drops,total_us,peak_us;
    unsigned rd28,wr22,wr21,triple;
    unsigned group_loss[4],last7[3],changes7[3],samples7,details;
    struct d5_row row[D5_ROWS];
    struct d5_detail detail[5];
};
struct h33_point { unsigned ms, data[6]; };
struct h33_trace {
    unsigned magic, seq, before, serial, start_free, end_free, mask, file;
    struct h33_point p[9];
};
struct h34_point {
    unsigned ms, serial, file, valid;
    unsigned counters[16];
};
struct h34_trace {
    unsigned magic,seq,before,file,mask,serial,version,slots;
    struct h34_point p[7];
};
union s34_storage {
    unsigned bytes[1024];
    struct {
        struct d5_log dma;
        struct h33_trace phase;
        struct h34_trace owners;
        unsigned route7;
    } report;
};
_Static_assert(sizeof(struct d5_log)==3200,"wire size");
_Static_assert(sizeof(struct h33_trace)==284,"previous wire size");
_Static_assert(sizeof(struct h34_trace)==592,"ownership wire size");
_Static_assert(sizeof(union s34_storage)==4096,"bounded table");
#endif
