#!/usr/bin/env python3
"""Extract the first 56 rows of a trusted Canon JPEG without requantizing."""
from pathlib import Path
from hashlib import sha256
import sys,json
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'private/organization/s39-tests/decode'
sys.path.insert(0,str(ROOT/'research/s32/decoder'))
import prove
def take(path,rows=56):
    b=path.read_bytes()
    core,ht,clean,sof=prove.parse(path)
    assert len(core)==587 and sof==136
    start=len(b)-len(clean)+2
    assert b[start:]==clean[2:]
    hdr=bytearray(clean[:589])
    hdr[sof+5:sof+7]=rows.to_bytes(2,'big')
    bits=0
    left=0
    i=start+587
    tables={}
    for q,table in ht.items():
        t={}
        code=0
        idx=17
        for k,count in enumerate(table[1:17],1):
            for _ in range(count):
                t[(k,code)]=table[idx];idx+=1;code+=1
            code<<=1
        tables[q]=t
    def get(n):
        nonlocal i,bits,left
        while left<n:
            v=b[i];i+=1
            if v==255:
                assert b[i]==0
                i+=1
            bits=(bits<<8|v)&0xffffffff
            left+=8
        left-=n
        return (bits>>left)&((1<<n)-1)
    def symbol(q):
        t=tables[q];c=0
        for k in range(1,17):
            c=c*2+get(1)
            if (k,c) in t:return t[k,c]
        raise ValueError('bad symbol')
    for m in range((5184//16)*(rows//8)):
        for z in (0,0,1,1):
            get(symbol(z));a=1
            while a<64:
                s=symbol(z+16)
                if s==0:break
                a+=1+(s>>4);assert a<=64
                get(s&15)
    end=i
    if b[i-2:i]==b'\xff\0':end-=1
    last=b[end-1]|((1<<left)-1)
    tail=bytes([last])+bytes(int(last==255))+b'\xff\xd9'
    jpg=bytes(hdr)+b[start+587:end-1]+tail
    report=dict(name=path.parent.name,size=len(b),source_sha256=sha256(b).hexdigest(),offset=start,
                entropy=start+587,stop_exclusive=end-1,copy=end-1-start,sof=sof,fill=left,
                original_last=b[end-1],append=tail.hex(),jpg_n=len(jpg),jpg_sha256=sha256(jpg).hexdigest(),
                changes={str(j):[clean[j],hdr[j]] for j in range(len(hdr)) if hdr[j]!=clean[j]})
    return jpg,report
if __name__=='__main__':
    file=ROOT/'private/studio-link/samples/20261226-161324-423801/source.JPG'
    jpg,info=take(file)
    (OUT/'first.jpg').write_bytes(jpg)
    (OUT/'first.json').write_text(json.dumps(info,indent=2))
    print(info)
