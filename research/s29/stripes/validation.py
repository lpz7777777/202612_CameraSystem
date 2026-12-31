#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Negative controls, coefficient-domain oracle, real S28 CR2 marker gate."""
import ctypes as C
import json,os,subprocess,tempfile
from pathlib import Path
from bridge import HERE,ROOT,Host,archive,build
from stripes import SOI,EOI,H,W,parse,merge,need,interval,digest,SIZES

def scanner(tmp):
    # Compile only the shipping, unmodified cr_scan. Substitute a tiny
    # bounds-checked RAM reader for cr_at() so there is no filesystem access.
    src=(ROOT/'firmware/s28/src/storage/cr2_preview.inc').read_text()
    original=src[src.index('static unsigned cr_scan('):src.index('static unsigned cr_hash(')]
    code="""
#include <string.h>
typedef struct { const unsigned char *ptr; unsigned n; } FILE;
static int cr_at(FILE *f,unsigned offset,unsigned char *buf,unsigned len) {
    if (offset>f->n || len>f->n-offset) return 0;
    memcpy(buf,f->ptr+offset,len);
    return 1;
}
"""+original+"""
unsigned scan(const unsigned char *src,unsigned len){
    FILE f={src,len};
    unsigned char dma[1024];
    return cr_scan(&f,len,dma);
}
"""
    subprocess.run(['gcc','-O2','-shared','-fPIC','-Wall','-Werror','-x','c','-','-o','crscan.so'],
                   input=code,text=True,cwd=tmp,env=dict(os.environ,TMPDIR=str(tmp)),check=True)
    scan=C.CDLL(str(tmp/'crscan.so')).scan
    scan.argtypes=[C.c_void_p,C.c_uint]
    scan.restype=C.c_uint
    return lambda b: scan(b,len(b))

def wrap(host,data,ri,meta):
    func=host.so.transcode
    func.argtypes=[C.c_void_p,C.c_size_t,C.c_uint,C.POINTER(C.c_void_p)]
    func.restype=C.c_size_t
    out=C.c_void_p()
    try:
        n=func(data,len(data),ri,C.byref(out))
        need(n and out.value,'transcode failed')
        bare=C.string_at(out,n)
        need(bare[:2]==SOI,'bare JPEG')
        return SOI+meta+bare[2:]
    finally:
        host.so.drop(out)

def negative(host):
    _,_,ref,_=archive(3172)
    t=parse(ref)
    plain=host.encode(host.pack(bytes([100,110,120])*W*8),8)
    parts=parse(plain)
    def expect(label,f):
        try: f()
        except ValueError as e:
            print('PASS rejected',label,'-',e)
            return
        raise RuntimeError('accepted bad '+label)

    def seq(test=plain,count=H//8,offset=0):
        return b''.join(merge(t,8,((i+offset,test) for i in range(count))))
    good=seq()
    need(parse(good).rst==431,'positive control')
    # Coalescing related tables into one segment is legal. The table IDs,
    # symbols and quantization values are what must be compared.
    def segment(tag,payload):
        return bytes((255,tag))+(len(payload)+2).to_bytes(2,'big')+payload
    q,ht=parts.q,parts.ht
    core=parts.core
    packed=SOI+segment(219,q)+core[core.index(b'\xff\xc0'):core.index(b'\xff\xc4')]+segment(196,ht)+core[-14:]
    need(seq(packed+parts.entropy+EOI)==good,'packed tables rejected')
    print('PASS separate and packed tables produce identical merged data')
    def replace(b,at,n):
        return b[:at]+bytes([n])+b[at+1:]
    expect('incompatible DQT',lambda:seq(replace(plain,plain.index(b'\xff\xdb')+5,7)))
    expect('incompatible DHT',lambda:seq(replace(plain,plain.index(b'\xff\xc4')+21,9)))
    expect('sampling 420',lambda:seq(replace(plain,plain.index(b'\xff\xc0')+11,34)))
    expect('height mismatch',lambda:seq(replace(plain,plain.index(b'\xff\xc0')+6,16)))
    expect('progressive SOF',lambda:seq(replace(plain,plain.index(b'\xff\xc0')+1,194)))
    expect('bad SOS',lambda:seq(replace(plain,plain.index(b'\xff\xda')+6,17)))
    expect('in-band APP1',lambda:seq(SOI+t.meta+plain[2:]))
    expect('partial marker',lambda:seq(plain[:-1]))
    expect('absent band',lambda:seq(count=H//8-1))
    expect('extra band',lambda:seq(count=H//8+1))
    expect('out of order',lambda:seq(offset=1))
    expect('bad height',lambda:interval(12))
    expect('embedded restart',lambda:seq(plain[:-2]+b'\xff\xd0\0'+EOI))
    expect('wrong RST order',lambda:parse(good.replace(b'\xff\xd0',b'\xff\xd2',1)))
    expect('missing RST',lambda:parse(good.replace(b'\xff\xd0',b'',1)))
    expect('zero DRI',lambda:parse(good.replace(b'\xff\xdd\x00\x04\x01\x44',b'\xff\xdd\x00\x04\x00\x00',1)))
    expect('multiple scans',lambda:seq(plain[:-2]+core[-14:]+parts.entropy+EOI))
    expect('duplicated table',lambda:seq(SOI+segment(219,q)+plain[2:]))
    expect('table length',lambda:seq(SOI+segment(219,q[:-1])+plain[2:]))
    expect('bad stuffed byte',lambda:seq(plain[:-2]+b'\xff'+EOI))

def main():
    measurements=json.loads((HERE/'measurements.json').read_text())
    need([r['frame'] for r in measurements]==list(range(3166,3178)),'expected 12 frames')
    with tempfile.TemporaryDirectory(dir=HERE,prefix='gate-') as path:
        tmp=Path(path)
        build(tmp)
        check=scanner(tmp)
        host=Host(tmp)
        negative(host)
        for m in measurements:
            frame=m['frame']
            _,_,ref,_=archive(frame)
            full=parse(ref)
            need(check(ref)==2+len(full.meta),'unmodified CR2 admission')
            need([c['rows'] for c in m['checks']]==list(SIZES),'missing geometry')
            for c in m['checks']:
                ri=interval(c['rows'])
                dri=wrap(host,ref,ri,full.meta)
                need(digest(dri)==c['jpeg_sha256'],'coefficient oracle disagrees')
                need(check(dri)==0,'unexpected CR2 admission')
                restored=wrap(host,dri,0,full.meta)
                need(restored==ref,'coefficient roundtrip')
            print('PASS',frame,'4 DRI coefficient transcodes matched stripes and were rejected by S28 cr_scan; 4 exact roundtrips')
    print('PASS 12 original Studio JPEGs accepted by S28 cr_scan, 48 DRI refusals, 48 exact returns')

if __name__=='__main__': main()
