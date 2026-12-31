#!/usr/bin/env python3
"""Exercise the real generated S35 USB/worker code with the S30 mock camera.
Run from WSL. No SDK, camera, USB enumeration, or card operations.
"""
from pathlib import Path
import hashlib
import tempfile
import subprocess
import ast
import json
import os
import sys

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parents[1]/'s30/remote/check'
TREE=(Path(sys.argv[1]) if len(sys.argv)==2 else
      Path((Path.home()/'ml700d-work/s35.path').read_text().strip()))
SRC=TREE/'src'

def one(text,a,b):
    if text.count(a)!=1: raise ValueError(a)
    return text.replace(a,b)

def fixture():
    # Same wire, allocator, frame, menu and key fixtures as S30.1.
    t=(HERE.parents[1]/'link/ptp/check.c').read_text().split('int main(void)')[0]
    t=one(t,'static unsigned cli(void) {assert(!critical);',
            'static void interrupt_point(void);\nstatic unsigned cli(void) {assert(!critical);interrupt_point();')
    t=one(t,'struct {unsigned job_state;}', 'struct {unsigned job_state; int raw_shutter;}')
    t=one(t,'unsigned dec,grade,enc;', 'unsigned dec,grade,enc,tries;')
    t=one(t,'#include "studio_link.inc"', '''static unsigned sl_fault=8,lab_wait=5,lab_stage=54;
static unsigned GetFreeMemForMalloc(void){return 16616;}
''' + (PRIOR/'mocks.h').read_text())
    return one(t,'#include "studio_link.inc"',"""static unsigned lab_job_serial;
#include "s35_storage.h"
static struct mock_tables {union s35_storage s35;} mock_table, *studio_tables=&mock_table;
static unsigned studio_cache_counts(void){return 0x10007;}
static int studio_owned_stat(unsigned *o){for(unsigned j=0;j<16;j++)o[j]=111+j;return 1;}
static int studio_heap_stat(unsigned *o){for(unsigned j=0;j<6;j++)o[j]=42;return 1;}
#include "h33.inc"
#include "studio_link.inc"
""")

def check_source():
    for name,file in [('probe/watch.inc','d5_watch.inc'),('probe/heap.inc','h33.inc'),('probe/storage.h','s35_storage.h')]:
        assert (HERE.parent/name).read_text() in (SRC/file).read_text(),name
    for name in ('surface.inc','screen/panel.inc'):
        assert (PRIOR.parent/name).read_text()==(SRC/('rs_'+Path(name).name)).read_text()
    body=(SRC/'studio_link.inc').read_text()
    assert '#define SL_JSON       768u' in body
    lines=body.split('return snprintf(buf,SL_JSON,')[-1].split(',\n        sl_epoch')[0].splitlines()
    fmt=''.join(ast.literal_eval(x.strip()) for x in lines if x)
    fields=[k for k,v in json.loads(fmt.replace('%d','0')).items() if v==0]
    assert len(fields)==37 and {'small','wait','stage','tries','io'}.issubset(fields)
    flags={'write','paused','persistent','busy','screen','menu','playback'}
    upper=len(fmt % tuple(1 if k in flags else -2147483648 for k in fields))
    assert upper<768
    print('PASS S35 status upper bound',upper,'+ 1 terminator, limit 768',flush=True)
    for name in ['studio_link.inc','studio_link_io.inc','rs_console.inc','rs_worker.inc']:
        print(name,hashlib.sha256((SRC/name).read_bytes()).hexdigest(),flush=True)

def run_fixture(src,label):
    with tempfile.TemporaryDirectory(prefix='s35-host-') as tmp:
        c=Path(tmp)/'check.c'
        c.write_text(src)
        # gcc for x86 has no ARM Thumb backend. Remove only this instruction-
        # selection attribute on the host copies, preserving function bodies.
        for name in ('studio_link.inc','studio_link_io.inc','rs_console.inc','rs_worker.inc',
                     'rs_panel.inc','rs_surface.inc','d5_watch.inc','h33.inc','s35_storage.h'):
            text=(SRC/name).read_text().replace('target("thumb"),noinline','noinline').replace('__attribute__((target("thumb")))','')
            (Path(tmp)/name).write_text(text)
        cmd=['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror',
            '-Wno-unused-parameter','-Wno-unused-function','-Wno-unused-variable',
            '-fno-sanitize-recover=all','-fsanitize=address,undefined','-no-pie',
            '-I',HERE,'-idirafter',SRC,c,'-o',Path(tmp)/'check']
        subprocess.run(cmd,check=True,env={**os.environ,'TMPDIR':tmp})
        lines=subprocess.check_output([cmd[-1]],text=True).splitlines()
    print(label)
    for line in lines:
        if not line.startswith('{'):
            print(line)
            continue
        s=json.loads(line)
        assert s['build']=='S35'
        if s['token']:
            assert s['write']==1 and s['lab'] in [0,1,2,3] and s['io']==8
            assert s['small']==16616 and s['stage']==54 and s['wait']==5
            assert all(k in s for k in ('lab_seq','lab_result','lab_frame','menu','playback','tries'))
        else:
            assert set(s)=={'build','magic','token','write'}
        print('PASS JSON length',len(line),'lab',s.get('lab','redacted'))

if __name__=='__main__':
    assert __debug__
    check_source()
    source=(HERE/'mock.inc').read_text()+fixture()
    exercise=(PRIOR/'exercise.c').read_text()
    # ID 10 is valid in S35. ID 12 remains out of range.
    exercise=one(exercise,'ASK(7,10,0,0,SL_INVALID);','ASK(7,12,0,0,SL_INVALID);')
    run_fixture(source+exercise.split('static void controls(void)')[0]+(HERE/'handoff.inc').read_text(),
                'S35 Canon SDK handoff only')
    run_fixture(source+exercise,'S30.2 backward compatibility, includes a simulated ID 9 release')
    print('PASS ASan + UBSan, no hardware calls')
