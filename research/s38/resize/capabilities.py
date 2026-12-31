"""Report the connected 700D's advertised image operations. No PTP writes."""
import sys,json
from pathlib import Path
from contextlib import contextmanager
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'studio-link'))
from transport._wpd import (Interface, DEVICE, VALUES, COLLECTION, CLIENT, COMMON, MTP, K, WSTR, REF,
                           U32, VOID, PTR, HR, Key, Guid, Variant, ole, check, devices)
from transport._com import apartment
@contextmanager
def opened():
    with apartment():
        cameras=devices()
        if len(cameras)!=1 or '700D' not in str(cameras[0]): raise RuntimeError('One 700D required')
        with Interface.create(*DEVICE) as dev:
            with Interface.create(*VALUES) as info:
                info.call(7,[K,WSTR],REF(Key(CLIENT,2)),'Studio 700D Imaging')
                for key,value in [(3,1),(4,0),(5,0),(8,0x20000)]:
                    info.call(9,[K,U32],REF(Key(CLIENT,key)),value)
                dev.call(3,[WSTR,VOID],cameras[0]['id'],info.pointer)
            try:yield dev
            finally:dev.call(8,[])
def supported(dev):
    out=VOID()
    with Interface.create(*VALUES) as req:
        req.call(27,[K,PTR(Guid)],REF(Key(COMMON,1001)),REF(MTP))
        req.call(9,[K,U32],REF(Key(COMMON,1002)),11)
        dev.call(4,[U32,VOID,PTR(VOID)],0,req.pointer,REF(out))
    with Interface(out,VALUES[0]) as r:
        status=HR()
        r.call(20,[K,PTR(HR)],REF(Key(COMMON,1003)),REF(status))
        check(status.value,'WPD image operations')
        ptr=VOID()
        r.call(34,[K,PTR(VOID)],REF(Key(MTP,1005)),REF(ptr))
        with Interface(ptr,COLLECTION[0]) as coll:
            n=U32()
            coll.call(3,[PTR(U32)],REF(n))
            if not 0<n.value<=1024: raise RuntimeError('Unexpected collection length')
            codes=set()
            for i in range(n.value):
                v=Variant()
                try:
                    coll.call(4,[U32,PTR(Variant)],i,REF(v))
                    if v.vt!=19: raise RuntimeError('Wrong variant type')
                    codes.add(v.u32)
                finally:ole.PropVariantClear(REF(v))
            return codes
if __name__=='__main__':
    with opened() as dev:ops=supported(dev)
    print(json.dumps(dict(operations=len(ops),image={hex(i):i in ops for i in [0x910a,0x912c,0x912d,0x912e,0x912f,0x9153,0x9997]})))
