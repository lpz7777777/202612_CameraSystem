#!/usr/bin/env python3
"""S37.1: reserve the carry-only area in Studio tables, outside FIO buffers."""
from pathlib import Path
import sys

def once(text,src,dst):
    if text.count(src)!=1:raise ValueError('Unexpected S37 marker '+src)
    return text.replace(src,dst)

def patch(s):
    s=once(s,'static void cr_drop(struct cr_job *c)', '''/* Only the one film_develop worker is registered. Borrowed across
 * its own pause/resume but inaccessible to another job until cr_drop.
 * These two sector slots never go to FIO, the DMA pool, or free(). */
static int cr37_worker;
static unsigned cr37_claimed;
_Static_assert(sizeof(st35.carry37)==1024,"two private sector slots");
static void cr_drop(struct cr_job *c)''')
    s=once(s,'    if (c->carry) free(c->carry);','''    if (c->carry) {
        c->carry=0;
        cr37_claimed=0;
    }''')
    return once(s,'''    /* Two independent sector slots. A denied allocation keeps S32.
     * Only the worker owns this memory; it survives trimming the optional
     * read-ahead pages but is never required for restart verification. */
    if (studio_lab_align && !studio_lab_io && c->shot->restart!=4 &&
        c->cap==65536u && heap>1536*1024+8192 && region>4096 &&
        cr_running(c) && !job_user_pause && rt_can_develop(0))
        c->carry=studio_rt_alloc(ST_RT_LAB,1024u,MEM_DMA|MEM_LAB_PIN);''',
'''    /* No heap fallback. A missing table, wrong task or second
     * claimant keeps the bounded in-page path. cr_fill independently
     * enforces all the original free-heap and region limits. */
    if (studio_lab_align && !studio_lab_io && c->shot->restart!=4 &&
        c->cap==65536u && studio_tables && lab_running && cr37_worker>0 &&
        cr37_worker==get_current_task_id() && !cr37_claimed &&
        cr_running(c) && !job_user_pause && rt_can_develop(0)) {
        cr37_claimed=1;
        c->carry=(unsigned char *)st35.carry37;
    }''')

def apply(tree):
    d=Path(tree)/'src'
    if 'unsigned carry37[256];' not in (d/'s35_storage.h').read_text():
        raise ValueError('Expected S37.1 fixed workspace')
    preview=patch((d/'cr2_preview.inc').read_text())
    lab=once((d/'lab.inc').read_text(),'''static void lab_developer(void *unused)
{
    studio_event_listen(ST_CH_WORK);''','''static void lab_developer(void *unused)
{
    cr37_worker=get_current_task_id();
    studio_event_listen(ST_CH_WORK);''')
    (d/'cr2_preview.inc').write_text(preview)
    (d/'lab.inc').write_text(lab)

if __name__=='__main__':apply(Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd())
