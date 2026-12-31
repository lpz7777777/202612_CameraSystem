# SPDX-License-Identifier: GPL-2.0-or-later
"""Construct disjoint S27 LUT views in emulated RAM without modifying any files."""
from struct import pack
from random import Random

def pages(cpu,stock,layers,base,seed=0):
    assert len(stock)==215686 and sum(layers)==33 and 1<=len(layers)<=11
    table=[]
    positions=list(range(len(layers)))
    Random(seed).shuffle(positions)
    desc=stock[:64]+pack('<II',0x37544c53,len(layers))
    ptr=[]
    guards=[]
    for idx,n in enumerate(layers):
        addr=base+positions[idx]*0x13000+32
        pos=64+len(table)*6534
        page=b'\xa3'*32+stock[pos:pos+n*6534]+b'\x59'*32
        guards.append((addr-32,page))
        cpu.mem_write(addr-32,page)
        ptr.append(addr)
        table.extend(addr+j*6534 for j in range(n))
    words=[*layers,*([0]*(11-len(layers))),*ptr,*([0]*(11-len(ptr)))]
    words.extend(table[(i+4)>>3] for i in range(256))
    desc+=pack('<278I',*words)
    assert len(desc)==1184
    return desc,guards


def verify(arm,old):
    """Exercise both physical layouts, EXIF dimensions and live context moves."""
    from check import chart, STOCK
    m=arm.cpu
    m.mem_map(0x500000,0x200000)
    region=0x500000
    asset,work,buf,saved=0x40000,0x100010,0x300014,0x390000
    alt_asset,alt_work=0x80000,0x200010
    ctx=arm.call('context_bytes')
    assert ctx==144
    def put(base,slot,stock,mode):
        if not mode:
            m.mem_write(slot,stock)
            return len(stock),[(slot,stock)]
        layers=([11,11,11],[6]*5+[3],[3]*11,[11,6,6,3,3,3,1])[mode-1]
        raw,guards=pages(m,stock,layers,base,seed=slot+mode)
        m.mem_write(slot,raw)
        return len(raw)|0x80000000,guards+[(slot,raw)]
    def check(guards,poison=False):
        for p,b in guards:
            assert m.mem_read(p,len(b))==b
            if poison:m.mem_write(p,b'\xda'*len(b))
    cases=transfers=0
    for look,stock in STOCK.items():
        for w,h,mode in ((160,120,1),(137,31,2),(5184,65,3),(4112,62,4)):
            expected_size=arm.call('workspace',w,h)
            data=chart(w,h)
            ref=old.run(look,w,h,data)
            size,guards=put(region,asset,stock,mode)
            assert arm.call('init',work,expected_size,asset,size,look,w,h)==1
            output=bytearray()
            for y in range(2*h):
                if mode==4 and y in (3,20,43,47,50,h,h+4,h+12,h+32):
                    m.mem_write(saved,bytes(m.mem_read(work,ctx)))
                    payload=bytes(m.mem_read(work+ctx,expected_size-ctx))
                    m.mem_write(saved,b'\xcc'*8)
                    m.mem_write(work,b'\xaa'*expected_size)
                    check(guards,True)
                    region=0xb00000-region
                    asset,alt_asset=alt_asset,asset
                    work,alt_work=alt_work,work
                    size,guards=put(region,asset,stock,transfers%5)
                    assert arm.call('resume',work,expected_size,asset,size,look,w,h,saved)==1
                    m.mem_write(work+ctx,payload)
                    transfers+=1
                if y<h:m.mem_write(buf,data[3*w*y:3*w*(y+1)])
                rc=arm.call('row',work,buf if y<h else 0,buf)
                assert rc in (0,1)
                if rc:output.extend(m.mem_read(buf,3*w))
                if len(output)==len(ref):break
            check(guards)
            assert output==ref,(look,w,h)
            cases+=1
    print('PASS S28 ARM split',cases,'views,',transfers,'moves across flat/3/6/11/mixed layouts, 10 films')
    stock=STOCK[1]
    desc,guards=pages(m,stock,[11]*3,region)
    tag=len(desc)|0x80000000
    size=arm.call('workspace',160,120)
    def init(data,length):
        m.mem_write(asset,data)
        return arm.call('init',work,size,asset,length,1,160,120)
    assert init(desc,tag)==1
    # Corrupt every part of the internal view including a plane end and its
    # last address-table entry. Never use a truncated file as the view.
    for k,v in [(64,0),(68,0),(68,12),(72,0),(72,34),(72,1),
                (116,0),(116,work),(116,asset),(116,0xfffffffe),
                (120,guards[0][0]+32),(160,0),(1180,0),(16,0),(4,0)]:
        assert not init(desc[:k]+pack('<I',v)+desc[k+4:],tag),(k,v)
    for length in (len(desc),tag-1,tag+1,0,215685):
        assert not init(desc,length)
    assert not init(stock,tag)
    for addr,page in guards:
        for idx in (32,len(page)-33):
            m.mem_write(addr+idx,bytes([page[idx]^1]))
            assert not init(desc,tag)
            m.mem_write(addr+idx,bytes([page[idx]]))
    assert init(desc,tag)
    print('PASS S28 malformed descriptors, overlaps, stale blue table, all page edges and length tags rejected')
