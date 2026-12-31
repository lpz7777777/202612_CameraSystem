#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Standalone S39 local 3247 evidence. Never touch earlier trial outputs."""
import cost, bands
from first import ROOT, OUT, prove, take
import ctypes as C
from hashlib import sha256
import json

def digest(data):
    return sha256(data).hexdigest()

def main():
    if not __debug__: raise RuntimeError("Enable assertions")
    folder=OUT/'sample3247'
    folder.mkdir(exist_ok=True,parents=True)
    bands.OUT=cost.OUT=folder
    expected=bands.compile_c()
    cost.make_tables(expected)
    bands.run('gcc','-std=c11','-Wall','-Werror','-O3','-fPIC','-shared',
              '-fsanitize=undefined','-fno-sanitize-recover=all','-I',folder,'-I',prove.s30,
              bands.HERE/'fast.c','-o',folder/'fast.so')
    lib=C.CDLL(str(folder/'fast.so'))
    sink=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_void_p,C.c_uint)
    chunks=[]
    @sink
    def output(context,p,n):
        chunks.append(C.string_at(p,n))
        return 1
    lib.begin39.argtypes=(C.c_char_p,C.c_uint,sink)
    lib.band39.argtypes=(C.c_uint,C.c_uint)
    lib.end39.argtypes=()
    path=ROOT/'private/studio-link/samples/20261226-163228-752584/source.JPG'
    orig=path.read_bytes()
    core,ht,clean,sof=prove.parse(path)
    assert ht==expected
    offset=len(core)+2
    scan=clean[offset:-2]
    assert orig.endswith(scan+b'\xff\xd9')
    truth=bands.run(folder/'uyvy',src=orig)
    assert len(truth)==35831808
    assert lib.begin39(scan,len(scan),output)==1
    report=[]
    assembled=sha256()
    for i,piece in enumerate(bands.pieces(clean,offset,sof,56)):
        y=56*i
        rows=min(56,3456-y)
        chunks.clear()
        assert lib.band39(rows,1)==1
        restored=piece[:offset]+b''.join(chunks)+b'\xff\xd9'
        assert restored==piece
        if not i:
            assert restored==take(path,56)[0]
        pixels=bands.run(folder/'uyvy',src=restored)
        assert pixels==truth[y*10368:(y+rows)*10368]
        assembled.update(pixels)
        report.append(dict(index=i,y=y,rows=rows,n=len(restored),sha256=digest(restored),
                           samples=len(pixels),uyvy_sha256=digest(pixels)))
    assert len(report)==62 and report[-1]['rows']==40 and lib.end39()==1
    assert assembled.hexdigest()==digest(truth)
    peak=max(report,key=lambda r:r['n'])
    summary=dict(frame=3247,rows=56,bands=62,source_n=len(orig),source_sha256=digest(orig),
                 first=report[0]['n'],max_bytes=peak['n'],max_y=peak['y'],
                 final_rows=report[-1]['rows'],max_pages=(peak['n']+4095)//4096,
                 over_128k=sum(v['n']>131072 for v in report),
                 over_144k=sum(v['n']>147456 for v in report),
                 samples=len(truth),uyvy_sha256=digest(truth),pixels_exact=True,
                 entropy_n=len(scan),entropy_sha256=digest(scan),rejoined_scan_exact=True,
                 fast_matches_all=True)
    (folder/'report.json').write_text(json.dumps(dict(summary=summary,strips=report),indent=2)+'\n')
    print(json.dumps(summary))

if __name__=='__main__':main()
