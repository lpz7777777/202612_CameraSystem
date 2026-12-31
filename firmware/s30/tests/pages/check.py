#!/usr/bin/env python3
"""Compile and replay the assembled S30 JPEG stream callbacks in host memory."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
import csv
import hashlib
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0,str(ROOT/'tools'))
from s28_log import parse


def extract(src):
    if (src/'s30_pages.inc').read_bytes() != (HERE.parents[1]/'pages.inc').read_bytes():
        raise ValueError('Assembled S30 page code differs from firmware/s30/pages.inc')
    text=(src/'lab.inc').read_text()
    assert '#define JS_CHUNK_BYTES 8192u' in (src/'jstream.h').read_text()
    assert text.count('s30_drop(&io);')==2 and text.count('s30_take(&io)')==1
    def part(start,end):
        a=text.index(start)
        return text[a:text.index(end,a)]
    abi=part('static unsigned lab_chunk_cap(void)','static volatile unsigned cr_progress')
    abi+=part('#define LAB_BLOCK','static int lab_abort(unsigned token)')
    abi+=part('static void lab_source_id(','static int lab_destination(')
    return abi


def main():
    if not __debug__:
        raise SystemExit('Run this test with assertions enabled')
    src=Path((Path.home()/'ml700d-work/s30.path').read_text().strip())/'src'
    lines=[]
    with TemporaryDirectory(prefix='s30-jpeg-pages-') as tmp:
        build=Path(tmp)
        abi=extract(src)
        print('abi.inc',hashlib.sha256(abi.encode()).hexdigest(),flush=True)
        (build/'abi.inc').write_text(abi)
        for filename in ['s30_pages.inc','byte_sum.inc']:
            data=(src/filename).read_bytes()
            print(filename,hashlib.sha256(data).hexdigest(),flush=True)
            (build/filename).write_bytes(data)
        binary=build/'exercise'
        run(['gcc','-O2','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-sign-compare',
             '-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie',
             '-I',build,HERE/'exercise.c','-o',binary],check=True)
        run([binary],check=True)
        for version,first,last in [('s27',3166,3171),('s28',3172,3177),('s29a',3178,3182)]:
            card=ROOT/f'private/organization/{version}-field/card'
            for number in range(first,last+1):
                file=f'100CANON/IMG_{number}.JPG'
                result=run([binary,str(number),card/'ML/FILM/BACKUP'/file,card/'DCIM'/file],
                           stdout=-1,check=True,text=True)
                lines.extend(result.stdout.splitlines())
    header='frame,KiB,layout,read,write,verify,bytes_in,bytes_out'
    rows=list(csv.DictReader([header]+lines))
    assert len(rows)==17*11
    field=ROOT/'private/organization/s28-field/card/ML/FILM/S28.LOG'
    actual={int(r['photo'][-8:-4]):r for r in map(parse,field.read_text().splitlines())}
    assert all(actual[n]['block']==32768 for n in range(3174,3178))
    for row in rows:
        n=int(row['frame'])
        if n in actual:
            assert int(row['bytes_in'])==actual[n]['rd'] and int(row['bytes_out'])==actual[n]['wr']
    for key in [(32,1),(56,1),(56,2),(64,1),(64,2)]:
        group=[r for r in rows if (int(r['KiB']),int(r['layout']))==key and 3174<=int(r['frame'])<=3177]
        assert len(group)==4
        counts=[sum(int(r[col]) for r in group) for col in ('read','write','verify')]
        if key==(32,1): baseline=sum(counts)
        print('3174-3177 KiB/layout',*key,'read/write/verify',*counts,'sum',sum(counts),
              'reduction %.2f%%'%(100*(1-sum(counts)/baseline)))
    print('PASS 17 JPEG pairs x 11 layouts x 2 packet shapes, complete readback and counters')
    (HERE/'calls.csv').write_text('\n'.join([header]+lines)+'\n')


if __name__=='__main__':
    main()
