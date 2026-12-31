"""S36. Offline control replay with 700D RAM buffers. Status timing is synthetic."""
import json
from segmented import Trial, Hold, ACTIVE, RENEW, POP_RENEW, JP_RAM, BASE, CTX, p
assert __debug__
A,B=360448,26984448
def replay(kind):
    h=Trial().prepare(blocks=(A,B))
    assert h.segments==[(0,A,ACTIVE)]
    assert h.read(0x31760,4)==(0xff4241fc,0,0,0xff4241ac)
    size=6813958
    # The chronological order is controlled by this fixture, not inferred
    # from the compressed byte count or observed camera timing.
    if kind in ('before_lower',):h.deliver(22,1)
    h.handoff()
    if kind=='after_lower':h.deliver(22,1)
    if kind=='after_jp':
        size=A
        h.jp(size)
        h.deliver(22,1)
        assert h.segments[-1]==(1,B,POP_RENEW)
    else:
        if kind not in ('before_lower','after_lower'):size=A-8
        h.jp(size)
    if kind=='before_lower' or kind=='after_lower':
        assert h.segments[-1]==(1,B,RENEW)
    assert h.actions.count('notify4')==0
    if kind!='missing_pop':
        h.deliver(22,4)
        assert h.actions.count('notify4')==1 and not h.val(h.slots[22]+4)
    else:
        assert h.val(h.slots[22]+4) and h.cbr and not h.released
        return dict(case=kind,outcome='hold',reason='W22 final Pop absent')
    inject={'missing_28':{28:[]},'missing_21':{21:[]}}.get(kind)
    try:result=h.teardown(inject)
    except Hold as exc:
        assert inject and not h.released
        return dict(case=kind,outcome='hold',reason=str(exc))
    assert result==size and h.cleanup==[(28,28),(21,21)]
    assert h.read(0x31760,1)==(0xff2c3014,) and h.read(0x3176c,1)==(0xff2c3020,)
    return dict(case=kind,outcome='model_only',launch=[hex(t[-1]) for t in h.segments],
                read_starts=sum(i==28 for i,j in h.starts),write_starts=len(h.segments),
                expected=size,reported=result,callbacks_removed=not h.cbr)
class Warm(Trial):
    def reset(self,case,blocks):
        super().reset(case,blocks)
        # Mixed encoder/decoder idle table as left by native unregister.
        self.write(0x31760,0xff2c3014,0xff2c3018,0xff2c301c,0xff2c3020)

def segmented_copy(n):
    # Supply the known bytes, not a synthetic claim of silicon output.
    # Feed them in the order actually requested by the controller.
    from pathlib import Path
    from hashlib import sha256
    src=p.ROOT/'private/organization/s31-tests/post3200/IMG_3200.JPG'
    assert sha256(src.read_bytes()).hexdigest()=='1fca5cb98d672aabb3e3b940b41a0c793c50e7e35d1b8d45d03cfc66391dcb1d'
    ref=p.stream(src.read_bytes())
    sizes=(A,)*(n-1)+(B,)
    h=Warm().prepare(blocks=sizes)
    assert h.read(0x31760,4)==(0xff4241fc,0xff2c3018,0xff2c301c,0xff4241ac)
    cursor=0
    saved=[]
    guard=b'\x5a'*4096
    for j,cap in enumerate(sizes):
        assert h.segments[-1]==(j,cap,RENEW if j else ACTIVE)
        region=bytearray(guard+b'\xcd'*cap+guard)
        used=min(cap,len(ref)-cursor)
        assert used>0
        region[4096:4096+used]=ref[cursor:cursor+used]
        cursor+=used
        if j+1<n:
            assert used==cap
            h.deliver(22,1)
        else:
            assert 0<used<cap and cursor==len(ref)
        assert region[:4096]==region[-4096:]==guard
        assert region[4096+used:-4096].count(0xcd)==cap-used
        saved.append(region[4096:4096+used])
    h.handoff()
    h.jp(cursor)
    h.deliver(22,4)
    assert h.actions.count('notify4')==1 and not h.val(h.slots[22]+4)
    assert h.teardown()==len(ref)
    assert h.read(0x31760,4)==(0xff2c3014,0xff2c3018,0xff2c301c,0xff2c3020)
    assert b''.join(saved)==ref
    return dict(warm_table=True,software_payload=True,bytes=len(ref),chunks=n,
                guard_pairs=n,controller_requests=len(h.segments))
if __name__=='__main__':
    x=[replay(k) for k in ('single','before_lower','after_lower','after_jp','missing_28','missing_21','missing_pop')]
    print(json.dumps(dict(external_hardware=False,synthetic_status=True,
         measured_transfer_bytes=False,events=x, copies=[segmented_copy(i) for i in (1,2,4,8)]),indent=2))
