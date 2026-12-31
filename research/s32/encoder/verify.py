#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S32 700D.115 host checks. No device I/O, JPEG encoding or image export."""
from pathlib import Path
import sys, json
from hashlib import sha256
from fixture import Host, ROOT, JP, PENDING, BASE, ENC, JP_RAM, word, dma_count
sys.path.insert(0,str(ROOT/'research/s31/accel'))
import strip_bound as sb
from stripes import parse

W,H=5184,3456
PARTS=(1,2,3,4,6,9,12)
def frame(stage,n=3200):
    return parse((ROOT/f'private/organization/s31-tests/{stage}{n}/IMG_{n}.JPG').read_bytes())

def capacity(core):
    """Repeat S31 DP independently for exact MCU counts, including last-byte stuffing."""
    t=sb.tables(core)
    y,c=sb.matrix(t[0],t[16]),sb.matrix(t[1],t[17])
    costs=[0]+[-1]*14
    tail=[sb.advance(s,'1'*((-len(s))%8))[1] for s in sb.states]
    sizes={}
    for n in range(1,W//16+1):
        for m in (y,y,c,c):
            costs=[max(costs[a]+m[a][b] for a in range(15) if costs[a]>=0 and m[a][b]>=0)
                   for b in range(15)]
        if n in [W//16//k for k in PARTS]:
            entropy=max(v+t for v,t in zip(costs,tail))
            full=entropy+len(core)+4
            sizes[W//16//n]=(entropy,full,(full+4095)&~4095)
    assert sizes[1]==(383940,384547,385024)
    return sizes

def signed(n,bits=32):
    return n-(1<<bits) if n&(1<<(bits-1)) else n

def spans(words,pc):
    """Walk every input/output run using signed DIGIC V EDMAC offsets."""
    n,b,a,ob,pb,oa,pa,last=words
    nx,ny=n&65535,n>>16
    for j in range(ny+1):
        for i in range(nx+1):
            block=a if i<nx else b
            width=block&65535
            repeat=(a if j<ny else b)>>16
            assert 0<width<=32767 and repeat<32768
            for l in range(repeat+1):
                yield pc,pc+width
                pc+=width
                if l<repeat:pc+=signed(oa if i<nx else ob,19)
            pc+=signed(last if i==nx else pa if j<ny else pb)

def mapped(words,offset,total,start=0):
    # Fail on every repeated, skipped or out-of-range byte. No image needed.
    touched=bytearray(total)
    count=0
    for l,r in spans(words,offset):
        assert start<=l<r<=start+total
        l-=start
        r-=start
        assert not any(touched[l:r])
        touched[l:r]=bytes([1])*(r-l)
        count+=r-l
    assert count==dma_count(words)
    return touched

def check_runs(frame_size,mode):
    h=Host()
    rows=[]
    for k in PARTS:
        width=W//k
        entropy,size,cap=frame_size[k]
        assert width%16==0 and W==k*width
        assert cap==((607+(383940+k-1)//k+4095)&~4095)
        # Host supports two layouts: full pitch with x offset, or a tightly packed tile.
        combined=bytearray(2*W*8)
        for i in range(k):
            x=i*width
            pitch=W if mode=='band' else width
            h.trial(width,8,cap,pitch=pitch,x=x if mode=='band' else 0)
            s,=h.attempts
            assert s['width']==width and s['height']==8
            assert s['read']==width*8*2 and s['write']==cap
            assert s['offset']==(2*x if mode=='band' else 0)
            rd,wr=h.packets[0]
            mask=mapped(rd,s['offset'],pitch*2*8)
            assert all(mapped(wr,0,cap))
            expect=bytearray(pitch*2*8)
            for y in range(8):
                pos=y*pitch*2+s['offset']
                expect[pos:pos+2*width]=bytes([1])*(2*width)
                pos=(y*W+x)*2
                assert not any(combined[pos:pos+2*width])
                combined[pos:pos+2*width]=bytes([1])*(2*width)
            assert mask==expect
            check_cleanup(h)
        assert all(combined)
        rows.append(dict(parts=k,width=width,height=8,blocks_per_photo=k*(H//8),
                         read=width*16,entropy_cap=entropy,jpeg_cap=size,write=cap,
                         input_plus_output=width*16+cap,band_plus_output=W*16+cap,
                         maps_verified=k,covered_once=len(combined)))
    print('PASS',mode,'all',sum(r['maps_verified'] for r in rows),'tiles and output maps',file=sys.stderr)
    return rows

def check_cleanup(h):
    assert not h.cbr and not h.event_mask
    assert h.actions.count('lock')==h.actions.count('unlock')==len(h.attempts)
    assert h.val(ENC)==h.val(ENC+4)==0
    assert h.val(JP_RAM+96)==word(0x2c3558) and h.val(JP_RAM+84)==word(0x2c354c)
    assert h.deadlines==[30000]*len(h.attempts)

def geometry():
    h=Host()
    cases=[]
    for w,y in [(5184,n) for n in (8,16,24,32,64,3456)]+[(2592,8),(1728,8),(1296,8),(16,8),(32,8),(144,8)]:
        h.trial(w,y)
        s,=h.attempts
        assert (s['width'],s['height'],s['read'])==(w,y,w*y*2)
        rd=h.packets[0][0]
        assert all(mapped(rd,0,s['read']))
        check_cleanup(h)
        cases.append([w,y,s['read']])
    h.trial(w=W,h=8,pitch=W,y=3448)
    assert h.attempts[0]['offset']==2*W*3448
    assert all(mapped(h.packets[0][0],2*W*3448,2*W*8,2*W*3448))
    h.trial(w=W+1,h=9)
    assert (h.attempts[0]['width'],h.attempts[0]['height'])==(W,8)
    h.trial(h=8192)
    assert h.assertion and not h.attempts
    probes=[1,15,16,17,24,31,32,33,48,64,65503,65504,65505,65519,65520,65535,65536,
            65537,98304,131072,196608,384547,385024,6841697]
    for n in probes:
        h.trial(cap=n,case='exact')
        assert h.attempts[0]['write']==(n+31)&~31
        check_cleanup(h)
    print('PASS 12 full maps, last-row offset, alignment and',len(probes),'write sizes',file=sys.stderr)
    return dict(complete_raster_cases=cases,last_row_verified=True,capacity_probes=len(probes),
                test_5185x9=[5184,8],test_5184x8192='driver assertion',write_roundup=32)

def cases():
    h=Host()
    results={}
    # Synthetic timeouts, zero-length data and orderings are negative tests.
    # This does not predict real interrupt timing.
    for case,code,n in [
        ('normal',0,8192),('exact',0,385024),('reverse',9,PENDING),
        ('reverse_full',0,385024),('reverse_pop',0,8192),('early',9,PENDING),
        ('timeout',9,PENDING),('jp_error',1,PENDING),('write_pop',0,8192),
        ('write_abort',0,8192),('tiny',0,0),('retry',0,8192),('exhaust',13,PENDING),
        ('cancel',0,0),('cancel_R',0,0),('cancel_W',9,PENDING),
        ('cancel_both',9,PENDING),('cancel_core',0,0),('lock_error',0,8192)]:
        h.trial(case=case)
        assert h.code==code and h.result==n
        count=50 if case=='exhaust' else 2 if case=='retry' else 1
        assert len(h.attempts)==count
        assert [s['scale'] for s in h.attempts]==[(5000//(50-i))&255 for i in range(count)]
        check_cleanup(h)
        results[case]=dict(code=h.code,length=h.result if h.result!=PENDING else None,
            started=count,scale_bytes=[s['scale'] for s in h.attempts],
            actions=h.actions[:10],events=h.signals[:6],diagnostics=h.notices)
    print('PASS',len(results),'synthetic controller scenarios including interrupts, cancel and timeout',file=sys.stderr)
    return results

def tables(ref):
    h=Host()
    original=frame('pre')
    others=[frame('post',n) for n in (3201,3202)]
    assert original.ht==ref.ht and all(r.core==ref.core for r in others)
    report=[]
    for kind in (0,1,2):
        h.trial(kind=kind)
        ht=b''.join(bytes([k])+h.table(addr,n) for k,addr,n in
                    [(0,1024,28),(1,1088,28),(16,1280,178),(17,1536,178)])
        dqt=b'\0'+h.table(512,64)+b'\1'+h.table(576,64)
        assert ht==ref.ht
        assert sorted(dqt[1:65])!=sorted(ref.q[1:65])
        assert sorted(dqt[66:])!=sorted(ref.q[66:])
        def mismatch(b):return sum(i!=j for i,j in zip(b,dqt))
        report.append(dict(selector=kind,huffman_equal=True,
            dqt_words_sha256=sha256(dqt).hexdigest(),
            dqt_direct_mismatches_studio=mismatch(ref.q),
            dqt_direct_mismatches_camera=mismatch(original.q),
            different_multisets_even_without_order=True))
    # Software-to-model transfer check only. A separate guest buffer holds
    # Studio DQT bytes and the verified DHT payload in the native field layout.
    # Direct invocation of an isolated table formatter only, no driver operation.
    qbuf,hbuf=0x97000,0x98000
    h.uc.mem_write(qbuf,ref.q[1:65]+ref.q[66:])
    for off,pos,n in [(0,1,28),(48,30,28),(96,59,178),(276,238,178)]:
        h.uc.mem_write(hbuf+off,ref.ht[pos:pos+n])
    h.uc.mem_write(JP,bytes(4096))
    h.write(0xf0000,100)
    h.enter(BASE+0x2c34cc,1728,8,hbuf,qbuf)
    assert h.table(512,128)==ref.q[1:65]+ref.q[66:]
    ht=b''.join(bytes([k])+h.table(addr,n) for k,addr,n in
                [(0,1024,28),(1,1088,28),(16,1280,178),(17,1536,178)])
    assert ht==ref.ht and h.val(JP+128)==(8<<16)|1728 and (h.val(JP+8)>>24)==100
    accepted=[]
    for q in range(101):
        h.trial(q=q)
        if h.attempts:
            assert h.attempts[0]['scale']==100 and h.code==0 and not h.assertion
            accepted.append(q)
        else:assert h.assertion and not h.actions
    assert accepted==list(range(2,99,2))
    print('PASS 101 quality fields, 3 native table selectors, 4 real JPEG headers, isolated table transfer',file=sys.stderr)
    return dict(header_checks=['3200 pre','3200 post','3201 post','3202 post'],
                studio_core=sb.CORE,supported_qs=accepted,first_scale=100,selectors=report,
                guest_table_bytes_exact=True,real_hardware_effect_unknown=True)

if __name__=='__main__':
    ref=frame('post')
    bounds=capacity(ref.core)
    a,b=check_runs(bounds,'band'),check_runs(bounds,'packed')
    assert a==b
    print(json.dumps(dict(scope='Offline ARM 700D.115 with synthetic events; no encoded image or timing',
        tiles=a,layouts=['band','packed'],geometry=geometry(),events=cases(),tables=tables(ref)),indent=2))

