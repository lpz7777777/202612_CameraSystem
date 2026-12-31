# SPDX-License-Identifier: GPL-2.0-or-later
"""S28-specific edge tests run from verify.py in the S15 harness."""
from struct import unpack


def layout(cpu,base,size,w,wide):
    # First 16 ARM words of struct sf_ctx, including the grey/wide union.
    ptr=unpack('<16I',cpu.cpu.mem_read(base,64))
    assert ptr[10]==wide
    if not wide:
        return
    _,_,ring,sources,near,far,tmp,even,odd,grain,_,sharp,coord,accum,vertical,local=ptr
    gw=w//8
    # The far line is read as halfwords. Odd grid widths put it two
    # bytes past a word boundary. Assembly tables require word alignment.
    assert not (far&1)
    assert all(not (p&3) for p in ptr[1:5]+ptr[6:10]+ptr[11:])
    assert accum+4*gw==coord and coord+3072==grain
    assert grain+1024<=sharp-4080 and sharp+4084<=local and local+2*w==ring
    assert odd-even==sources-odd==2*w
    assert sources<tmp and tmp+2*gw+82<=base+size
    assert vertical in (even,odd)
    assert vertical+4*gw==near and near+2*gw==far and far+2*gw<=vertical+2*w


def relocate(cpu,old,w,h,look,stock,rgb):
    # Move a live ARM context, ring state and BIN; overwrite the abandoned block.
    n=cpu.call('workspace',w,h)
    ctx=cpu.call('context_bytes')
    assert ctx==144 and n<=1047568
    a,b,asset,next_asset,buf,saved=0x100010,0x200010,0x40000,0x80000,0x300014,0x390000
    m=cpu.cpu
    m.mem_write(asset,stock)
    assert cpu.call('init',a,n,asset,len(stock),look,w,h)==1
    result=bytearray()
    for y in range(2*h):
        if y in (1,42,43,44,47,48,56,65,h-1,h,h+1,h+7,h+28):
            m.mem_write(saved,bytes(m.mem_read(a,ctx)))
            m.mem_write(saved,b'\xa5'*8)
            payload=bytes(m.mem_read(a+ctx,n-ctx))
            m.mem_write(a,b'\x55'*n)
            m.mem_write(asset,b'\xee'*len(stock))
            m.mem_write(next_asset,stock)
            assert cpu.call('resume',b,n,next_asset,len(stock),look,w,h,saved)==1
            m.mem_write(b+ctx,payload)
            a,b=b,a
            asset,next_asset=next_asset,asset
        if y<h:
            m.mem_write(buf,rgb[y*w*3:(y+1)*w*3])
        rc=cpu.call('row',a,buf if y<h else 0,buf)
        assert rc in (0,1)
        if rc:
            result.extend(m.mem_read(buf,w*3))
            if len(result)==len(rgb):
                break
    assert result==old.run(look,w,h,rgb,stock)


def verify(arm,old):
    from check import STOCK, chart, change
    for t in range(261121):
        assert (t+512)>>10==(t*4+2048)>>12
    # SMLAWB rounds down at bit 16. First truncating at bit 11 is
    # exact because the original additive bias is divisible by 2048.
    for n in (5,7):
        scale=(2**20+n*n//2)//(n*n)
        for x in range(255*n*n+1):
            assert x<32768 and scale<<5<2**31
            assert ((x*scale+129024)>>18)==((((scale<<5)*x>>16)+63)>>7)
    # Upper envelope for normalized vertical and two horizontal boxes,
    # including the reciprocal approximation and final half-up round.
    def box(peak,n):
        return (peak*n*((2**18+n//2)//n)+2**17)>>18
    maxima=[box(box(box(4096,(2*a+1)*(2*b+1)),2*a+1),2*b+1)
            for a in range(33) for b in range(33-a)]
    peak=max(maxima)
    gain=(100*185*4096+12750)//25500
    assert peak<=4107 and ((gain*peak+2048)>>12)<4096
    # Convex channel interpolation retains the same endpoint bounds,
    # including extreme signed offsets, sharpness and grain.
    noise=(24575*492*100+32768)>>16
    assert (-3072-17333+128-noise)>>8>=-160
    assert (65280+3072+17333+128+noise)>>8<=415
    print('PASS S28 detail rounding: 18872 inputs; Q12/clamp bounds: 561 radius pairs')
    assert 492*66<=32767<492*67
    assert (17333+128)*65536+32768+24575*492*66 < 2**31
    assert arm.call('workspace',5184,3456)==1047568
    assert arm.call('context_bytes')==144
    for w in range(4096,5185,8):
        assert 8*(w//8)>=4084
    print('PASS luma: 261121 sums; signed halfword, accumulator and workspace bounds')
    for w in (4088,4095,4096,4097,4104,4496,4504,5183,5184):
        h=67
        data=chart(w,h)
        for grain in (66,67):
            original=STOCK[9]
            try:
                raw=bytearray(original)
                raw[20:23]=bytes((grain,100,100))
                raw[26]=255
                custom=STOCK[9]=change(raw,[])
                assert arm.run(9,w,h,data)==old.run(9,w,h,data,custom)
                # Arm.run intentionally uses a workspace misaligned by four.
                base=0x100014
                layout(arm,base+4,arm.call('workspace',w,h)-4,w,
                       int(w>=4096 and not (w&7) and grain<=66))
            finally:
                STOCK[9]=original
    print('PASS 18 ARM layout/threshold combinations at 66/67 grain, 4088..5184 pixels')
    for w,look in [(4096,1),(4104,9),(5184,6),(5184,10)]:
        relocate(arm,old,w,81,look,STOCK[look],chart(w,81))
    print('PASS 4 ARM wide-table transfers with poisoned old addresses and repeated context/BIN moves')
