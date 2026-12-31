#!/usr/bin/env python3
"""Apply the S31 CR2 canvas lease to an assembled S30.2 source tree."""
from pathlib import Path
from hashlib import sha256

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]/'s28/src'
def once(s,old,new):
    if s.count(old)!=1:
        raise ValueError('S31 CR2 source mismatch: '+old)
    return s.replace(old,new)

def patch(src):
    cr=src['cr2_preview.inc']
    stream=src['stream.inc']
    shared=src['studio_lv_shared.inc']
    lv=src['studio_lv_filter.inc']
    cr=once(cr,'    unsigned pages;','    unsigned pages,loan;')
    cr=once(cr,'static void cr_trim(struct cr_job *c)\n{',
             '#include "s31_extra.inc"\nstatic void cr_trim(struct cr_job *c)\n{\n    cr_unlend(c);')
    # Between batches, the unconsumed tail is always in the mandatory pair.
    # Mid-batch, discard speculative reads and resume through the existing
    # reopen/revalidate path on a foreground request.
    stream=once(stream,'    if (!cr_running(c)) return 0;\n    /* An existing',
        '    if (!cr_running(c)) return 0;\n    if (cr_yield_canvas(c)) cr_unlend(c);\n    /* An existing')
    # A mode change can arrive between an initial admission probe and the
    # actual sleep. Always release before calling the blocking wait.
    stream=once(stream,'        if (!lab_pause(c->shot->token,0) || !cr_running(c)) return 0;',
        '''        cr_unlend(c);
        if (!lab_pause(c->shot->token,0) || !cr_running(c)) return 0;
#ifdef S28_CR_TRACE
        if (!lab_diag.cr_trimmed) cr_lend(c);
#endif''')
    check='if (job_user_pause || !rt_can_develop(0)) goto interrupted;'
    if stream.count(check)!=2: raise ValueError('unexpected handoff checks')
    stream=stream.replace(check,'if (job_user_pause || !rt_can_develop(0) || cr_yield_canvas(c)) goto interrupted;')
    # No speculative pointers are used by the interrupted path.
    stream=once(stream,'interrupted:\n            FIO_CloseFile(src);',
                  'interrupted:\n            cr_unlend(c);\n            FIO_CloseFile(src);')
    stream=once(stream,'done:\n    if (out) FIO_CloseFile(out);',
                  'done:\n    if (result) cr_unlend(c);\n    if (out) FIO_CloseFile(out);')
    shared=once(shared,'BMP_LOCK( slv_art_lease=0; )',
                      'BMP_LOCK( if (slv_art_lease==1) slv_art_lease=0; )')
    shared=once(shared,'if (slv_art_lease) studio_trim_graphics();',
                      'if (slv_art_lease==1) studio_trim_graphics();')
    # Snapshot both the pointer and the reason for denial inside a single
    # critical section. The worker may finish before the caller runs again.
    shared=once(shared,'static void *studio_canvas_take(int role)',
               'static void *studio_canvas_take(int role,int *defer)')
    shared=once(shared,'    uint8_t *p=0;', '    uint8_t *p=0;\n    *defer=0;')
    shared=once(shared,'            if (!slv_art_lease && studio_rt_can(role)',
               '''            if (slv_art_lease==2) *defer=1;
            else if (!slv_art_lease && studio_rt_can(role)''')
    shared=once(shared,'void *studio_lv_take(void)','void *studio_lv_take(int *defer)')
    shared=once(shared,'return studio_canvas_take(ST_RT_LIVE);','return studio_canvas_take(ST_RT_LIVE,defer);')
    shared+='\n#include "s31_lease.inc"\n'
    lv=once(lv,'extern void *studio_lv_take(void);','extern void *studio_lv_take(int *defer);')
    lv=once(lv,'        slv_alloc=studio_lv_take();',
              '''        int defer;
        slv_alloc=studio_lv_take(&defer);
        /* The worker will release after the admitted I/O. Give Canon the
         * current frame and retry next frame without a second canvas. */
        if (defer) return slv_pause(SLV_WAIT,now);''')
    return {'cr2_preview.inc':cr,'stream.inc':stream,'studio_lv_shared.inc':shared,
            'studio_lv_filter.inc':lv,'s31_extra.inc':(HERE/'extra.inc').read_text(),
            's31_lease.inc':(HERE/'lease.inc').read_text()}

def apply(tree):
    src=tree/'src'
    if not (tree/'platform/700D.115/internals.h').is_file() or not (src/'studio_link.inc').is_file():
        raise ValueError('Expected 700D.115 Studio tree')
    original={file:(src/file).read_text() for file in
              ('cr2_preview.inc','stream.inc','studio_lv_shared.inc','studio_lv_filter.inc')}
    for file,expected in [('cr2_preview.inc','1ff485c992e9a1f653c130410e6753be8270823b9bc43ee4802fa5554660bf72'),
                          ('stream.inc','2fec3b76e4f2416a38874be09f853305c6ade5d24e6315f67e9599f7c8b5811f')]:
        if sha256(original[file].encode()).hexdigest()!=expected:
            raise ValueError('Unexpected '+file)
    files=patch(original)
    for file,value in files.items():
        (src/file).write_text(value)

if __name__=='__main__':
    apply(Path.cwd())
