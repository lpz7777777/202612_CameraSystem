/* SPDX-License-Identifier: GPL-2.0-or-later
 * Isolated ARM guest only. No device-specific addresses, MMIO or OS calls.
 * The test scheduler serializes IRQ delivery. Concurrency remains unmodelled.
 */
typedef unsigned u32;
struct ticket {
    void (*pop)(u32);
    volatile u32 limit, phase, length, errors, reads, ends, pops, abort_r, abort_w;
};

enum { RUN, DRAIN, DONE, CANCEL, CLOSE };
enum { BAD_R=1, BAD_J=2, BAD_P=4, BAD_AR=8, BAD_AW=16, JP_ERROR=32, BAD_SIZE=64 };

void read_done(struct ticket *t) {
    t->reads++;
    if (t->phase != RUN || t->reads != 1) t->errors |= BAD_R;
}

void jp_end(struct ticket *t, u32 length) {
    t->ends++;
    if (t->phase != RUN || t->ends != 1) {
        t->errors |= BAD_J;
        return; /* Never turn CANCEL into another W22 pop. */
    }
    if (t->reads != 1) t->errors |= BAD_R;
    if (length <= 591 || length > t->limit) t->errors |= BAD_SIZE;
    t->length = length;
    t->phase = DRAIN;
    t->pop(22);
}

void jp_error(struct ticket *t, u32 error) {
    (void)error;
    t->errors |= JP_ERROR;
}

void pop_done(struct ticket *t) {
    t->pops++;
    if (t->phase != DRAIN || t->pops != 1) t->errors |= BAD_P;
    else t->phase = DONE;
}

void abort_read(struct ticket *t) {
    t->abort_r++;
    if ((t->phase != CLOSE && t->phase != CANCEL) || t->abort_r != 1)
        t->errors |= BAD_AR;
}

void abort_write(struct ticket *t) {
    t->abort_w++;
    if (t->phase != CANCEL || t->abort_w != 1) t->errors |= BAD_AW;
}

/* Return nonzero if the W22 abort can alias a pending pop. */
u32 cancel(struct ticket *t) {
    u32 ambiguous = t->phase == DRAIN;
    t->phase = CANCEL;
    return ambiguous;
}

u32 close_request(struct ticket *t) {
    if (t->errors || t->phase != DONE || t->reads != 1 || t->ends != 1 ||
        t->pops != 1 || t->abort_w || t->abort_r)
        return 0;
    t->phase = CLOSE;
    return 1;
}

u32 candidate(struct ticket *t) {
    if (t->errors || t->phase != CLOSE || t->abort_r != 1 || t->abort_w)
        return 0;
    return t->length;
}
