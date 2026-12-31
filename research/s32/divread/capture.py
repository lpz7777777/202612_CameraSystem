#!/usr/bin/env python3
"""Offline comparison against the stored 3205 S32 sample, no camera access."""
import json, tarfile, re
from decode import Host, BASE, SUITE
from fixture import ROM,ROOT,RAM,start,word

class Dcf(Host):
    def trace(self,u,pc,sz,_):
        if BASE+0x35b8ac<=pc<BASE+0x35bcf8 or BASE+0x35c008<=pc<BASE+0x35c034:return
        return super().trace(u,pc,sz,_)

def main():
    with tarfile.open(ROOT/'vendor/magiclantern-ed3e7c0df.tar.gz') as ar:
        src=ar.extractfile(next(x for x in ar if x.name.endswith('src/edmac.c'))).read().decode()
    def channels(name):
        row=next(l for l in src.splitlines() if name+'_edmacs[]' in l)
        return [int(x,16) for x in re.findall(r'0x[0-9a-fA-F]+',row)]
    assert channels('read')[10]==28 and channels('write')[13]==22
    assert channels('write')[11]==20
    assert ROM[0x35bf80:0x35bfa0].split(b'\0')[0].endswith(b'(YuvToDcf)')
    assert word(0x35bc4c)==0xe28f2fcb and 0x35bc4c+8+0xcb*4==0x35bf80
    d=Dcf()
    d.uc.mem_write(start,RAM)
    tables=set()
    trials=0
    sizes=[word(p)&255 for p in range(0x35b8ac,0x35bcf8,4) if word(p)&0xffffff00==0xe3520000]
    assert sorted(sizes)==[0,1,2,4,5,6,15,16]
    for size in sizes:
        for variant in (0,1,2,7):
            d.uc.mem_write(SUITE,bytes([0x55])*168)
            d.enter(BASE+0x35b8ac,0,SUITE,size,variant)
            t=d.read(SUITE,42)
            assert d.read(t[0],4)==(0x1000a,13,0x30003,0x20005)
            assert all(t[i:i+4]==(28,4,0x20000000,3) for i in (18,24))
            assert all(t[i:i+4]==(22,0,0x20000000,5) for i in (30,36))
            tables.add(t[0])
            trials+=1
    record=json.loads((ROOT/'private/studio-link/samples/20261222-212533-528443/digic.json').read_text('utf8'))
    rows=[r for r in record['rows'] if r['wr'] and r['write']==20]
    assert [r['first_tick'] for r in rows]==[1501,1618]
    assert [r['shadow'] for r in rows]==[[0,0,0,17],[10,0,0,17]]
    assert all(r['samples']==79 and r['write_dims']==[[17,3],[576,431],[576,431]] for r in rows)
    assert not any(r['read']==28 or r['write']==22 for r in record['rows'])
    out=dict(arm_trials=trials,resource_tables=len(tables),dcf_candidate=dict(read=28,input=3,output=5,write=22),
             observed_write=20,observed_link=17,observed_bytes=18*576*4*432,
             shadow3_index=[0,10],candidate_channels_observed=False)
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()

