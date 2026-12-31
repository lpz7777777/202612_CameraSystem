#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native cross-check of the optimized entropy split. No USB or camera."""
from cost import *
from bands import compile_c

def validate():
    ht=compile_c()
    make_tables(ht)
    run('gcc','-std=c11','-Wall','-Werror','-O3','-fPIC','-shared',
        '-fsanitize=undefined','-fno-sanitize-recover=all','-I',OUT,'-I',prove.s30,
        HERE/'fast.c','-o',OUT/'fast.so')
    lib=C.CDLL(str(OUT/'fast.so'))
    record=[]
    reject=False
    cb=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_void_p,C.c_uint)
    @cb
    def output(opaque,p,n):
        if reject:return 0
        record.append(C.string_at(p,n))
        return 1
    lib.begin39.argtypes=(C.c_char_p,C.c_uint,cb)
    lib.band39.argtypes=(C.c_uint,C.c_uint)
    lib.end39.argtypes=()
    for path in sorted((ROOT/'private/studio-link/samples').glob('*/source.JPG')):
        core,h,b,sof=prove.parse(path)
        assert ht==h
        offset=len(core)+2
        scan=b[offset:-2]
        for rows in [32,48,56,64,96]:
            assert lib.begin39(scan,len(scan),output)==1
            n=0
            for i,piece in enumerate(pieces(b,offset,sof,rows)):
                record.clear()
                assert lib.band39(min(rows,3456-i*rows),1)==1
                assert b''.join(record)==piece[offset:-2]
                n+=1
            assert lib.end39()==1
            yield dict(name=path.parent.name,rows=rows,bands=n)
        for limit in [0,1,128,4096]:
            assert lib.begin39(scan,limit,output)==1
            assert lib.band39(56,1)==0
        reject=True
        assert lib.begin39(scan,len(scan),output)==1
        assert lib.band39(56,1)==0
        reject=False
if __name__=='__main__':
    results=list(validate())
    print('PASS',len(results),'groups',sum(r['bands'] for r in results),'strips')
    (OUT/'fast.json').write_text(json.dumps(results,indent=2)+'\n')
