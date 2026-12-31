#!/usr/bin/env python3
"""Check S26 ticket handling, then run S21 simulated CR2 faults against S26."""
from pathlib import Path
import subprocess, tempfile

here = Path(__file__).resolve().parent
base = here.parent / 's21'
with tempfile.TemporaryDirectory(prefix="s26-faults-") as temp:
    for stem in ('test_pending','test_preview_faults'):
        if stem == 'test_pending':
            src = (here/'test_pending.c').read_text()
        else:
            src = (base/(stem+'.c')).read_text()
            # A blocking wait is now prohibited while either DCIM input is open.
            # Trigger cancellation at the eligibility probe instead of *during*
            # a wait which no longer runs for every admitted chunk.
            src = src.replace('if (commit) ++commit_now;', '''CHECK(!files[RAW].opened && !files[JPEG].opened);
    if (commit) ++commit_now;''')
            src = src.replace('    if (commit || (fault!=RESUME', '''    if (!commit && (fault==CANCEL_WRITE || fault==CANCEL_VERIFY))
    {
        struct memfile *t=files+active;
        if (t->pos>=8192 && ((fault==CANCEL_WRITE && t->writing) ||
            (fault==CANCEL_VERIFY && t->opened && !t->writing))) return 0;
    }
    if (commit || (fault!=RESUME''')
            src = src.replace('#include "cr2_preview.inc"', '''static struct { unsigned cr_chunk, cr_phase[4], wait, cr_max_io_us; } lab_diag;
static int job_user_pause,studio_lab_align=1;
#define ST_EV_CARD 16
#define lab_create_new FIO_CreateFile
static int lab_vacant(const char *path) { return !lab_exists(path); }
static int q_source_ok(const struct lab_request *j,int raw) { CHECK(j && raw); return 1; }
static unsigned get_us_clock(void) {static unsigned now;return now+=10;}
static void studio_rt_trace(unsigned kind,unsigned result,unsigned cap)
{CHECK(kind==ST_EV_CARD && result<=12 && cap==lab_diag.cr_chunk);}
#include "cr2_preview.inc"''')
        path=Path(temp)/stem
        path.with_suffix('.c').write_text(src)
        subprocess.run(['gcc','-std=c99','-Wall','-Wextra','-Werror','-O2','-fno-strict-aliasing',
                        '-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie',
                        '-I',here/'src/storage','-I',here/'src/lab',path.with_suffix('.c'),'-o',path],check=True)
        subprocess.run([path],cwd=here.parents[1],check=True)
