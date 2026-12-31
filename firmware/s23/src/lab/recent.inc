/* SPDX-License-Identifier: GPL-2.0-or-later
 * Bounded session history for Debug. No file accesses on the GUI thread.
 * Preserve each attempt, including partial completions and verification. */
static volatile unsigned lab_active_number;
static unsigned lab_number(const struct lab_request *j)
{
    if (j->manual || !j->slot) return 0;
    unsigned n=0;
    for (int i=21;i<25;i++) n=n*10+(j->path[i]-'0');
    return n;
}
struct recent_photo { unsigned number,stock,seconds,result,raw,disposition; };
static struct recent_photo recent_photos[6];
static volatile unsigned recent_total;
static void lab_remember(const struct lab_request *j,int result)
{
    if (!j->slot) return;
    struct recent_photo r={lab_number(j),j->id,
        ((unsigned)get_ms_clock()-lab_diag.start)/1000,
        result,lab_diag.raw,lab_diag.outcome};
    unsigned index=recent_total%COUNT(recent_photos);
    unsigned key=cli();
    recent_photos[index]=r;
    ++recent_total;
    sei(key);
}
