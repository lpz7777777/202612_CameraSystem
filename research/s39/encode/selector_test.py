#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use real ImagePlay 7 queue and ARM table formatter, never a device."""
from pathlib import Path
import json
import sys
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'private/organization/s39-tests/encode'
sys.path[:0] = [str(ROOT/'research/s38/decode'), str(ROOT/'research/s38/encode')]
from roundtrip import Roundtrip, LENGTH, JP, READ, WRITE
from fixture import Host, BASE, ROM, word
from sizing import ceiling

assert __debug__
T = ROM[0x86f5e0:0x86f5e0+589]
B = ceiling(T)
Q95 = (ROOT/'private/organization/s37a-tests/post3244/IMG_3244.JPG').read_bytes()


def dqts(jpeg):
    assert jpeg[:2] == b'\xff\xd8'
    p,t = 2,{}
    while jpeg[p+1] != 218:
        assert jpeg[p] == 255
        n = int.from_bytes(jpeg[p+2:p+4],'big')+2
        assert n > 3 and p+n <= len(jpeg)
        if jpeg[p+1]==219:
            assert (n-4)%65 == 0
            for i in range(p+4,p+n,65):
                assert jpeg[i] in (0,1) and jpeg[i] not in t
                t[jpeg[i]]=jpeg[i+1:i+65]
        p+=n
    return t[0]+t[1]


TARGET = dqts(Q95)
assert sum(TARGET)==927
SLOTS = [word(i)-BASE for i in (0x579768,0x57976c,0x579788)]
BANK = [ROM[i:i+128] for i in SLOTS]
REAL = dqts((ROOT/'private/organization/s38a-tests/chart/261226-160445/output.jpg').read_bytes())
assert REAL == bytes([1])*128 and TARGET not in BANK and REAL not in BANK
assert list(map(sum,BANK)) == [748,1858,5501]


def submit(w,h,cap,kind):
    guest = Roundtrip()
    guest.limit,guest.table,guest.w,guest.h=cap,kind,w,h
    guest.opcode,guest.requested,guest.coverage,guest.chart,guest.model=1,(7,),[],None,{}
    guest.scenario('encode',size=15073)
    assert not guest.stuck and not guest.busy34() and not guest.pending and not guest.cbr
    assert guest.completed == [0] and guest.val(LENGTH) == 65536
    assert guest.coverage[0]['bytes']==2*w*h
    assert [(x[0],x[-1]) for x in guest.seen] == [(WRITE,cap),(READ,2*w*h)]
    assert bytes(guest.uc.mem_read(JP+512,128)) == BANK[kind]
    assert guest.val(JP+8) == 0x64020001
    bound = (w//16)*(h//8)*1536+591
    assert cap>bound
    return dict(w=w,h=h,kind=kind,packed=2*w*h,capacity=cap,ceiling=bound,
                pitch=w,tail=guest.coverage[0]['tail'],resource_released=True)


def verify():
    g = Host()
    for kind in range(3):
        ok=[]
        for q in range(101):
            g.trial(1728,8,196608,q=q,kind=kind)
            if g.attempts:
                assert g.code==0 and len(g.attempts)==1 and g.attempts[0]['scale']==100
                assert g.table(512,128) == BANK[kind]
                ok.append(q)
            else:
                assert g.assertion and not g.actions
        assert ok == list(range(2,99,2))
    samples=[submit(w,h,cap,k) for w,h,cap in ((1728,8,196608),(5184,8,524288),
                     (5184,16,1048576),(160,120,262144)) for k in range(3)]

    # Lower formatter only. No transaction is pending in the guest. This plain
    # API accepts a supplied DQT while the high-level producer cannot.
    formatter=[]
    g.trial(1728,8,196608)
    qbuf = 0x97000
    g.uc.mem_write(qbuf,TARGET)
    for w,h in ((1728,8),(5184,8),(5184,16),(160,120)):
        g.uc.mem_write(JP,bytes(4096))
        g.write(0xf0000,100)
        g.enter(BASE+0x2c34cc,w,h,word(0x579640),qbuf)
        assert g.val(JP+128)==w+(h<<16) and g.table(512,128) == TARGET
        assert g.val(JP+8)==0x64020001
        for off,offset,n in ((1024,160,28),(1088,189,28),(1280,218,178),(1536,397,178)):
            assert g.table(off,n)==T[offset:offset+n]
        formatter.append([w,h])
    return dict(queue=samples,tests=303,allowed_q=ok,first_scale=100,
                raw_table_sums=list(map(sum,BANK)),actual_s38a_sum=sum(REAL),
                q95_sum=sum(TARGET),q95_sha256=sha256(TARGET).hexdigest(),
                formatter_only=formatter,pixel_output=False)


if __name__ == '__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'selectors.json').write_text(json.dumps(verify(),indent=2)+'\n')
