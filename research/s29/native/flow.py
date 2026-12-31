#!/usr/bin/env python3
"""Read-only, fixed-image analysis of the 700D.115 JPEG and EDMAC paths.
All numbers in POINTS are ROM1 file positions, used for QEMU host coverage only.
No function pointers are exposed to a camera build.
"""
from pathlib import Path
import json,re,hashlib,struct
ROOT=Path(__file__).resolve().parents[3]
BASE=0xff000000
POINTS={
 0x3c5b00:'Init.Decode',0x3c5b24:'Init.Encode',
 0x23947c:'Driver.DecodeA',0x239640:'Driver.DecodeB',
 0x4006a4:'Dec.SelectChannels',0x40034c:'Dec.Request',
 0x4003ec:'Dec.LockCandidate',0x40042c:'Dec.Wait',0x400620:'Dec.JP51Setup',
 0x400640:'Dec.ConnectRead5',0x40068c:'Dec.PackStart',0x400764:'Dec.Cancel',
 0x40091c:'Dec.Unlock',0x400f9c:'Dec.Update',0x401090:'Dec.SetWrite',
 0x40109c:'Dec.ConnectWrite3',0x4010e0:'Dec.Resume',0x401144:'Dec.StartWrite',
 0x401278:'Dec.Abort',0x401394:'Dec.AbortChannel',0x401610:'Div.SelectChannels',
 0x4014cc:'Div.Request',0x401540:'Div.Lock',0x40159c:'Div.JP51Setup',
 0x4015bc:'Div.ConnectRead5',0x40160c:'Div.PackStart',
 0x23aadc:'Driver.EncodeParams',0x23ab04:'Driver.Encode',
 0x406d2c:'Enc.Request',0x406d80:'Enc.Lock',0x406e6c:'Enc.ConnectWrite5',
 0x406ff4:'Enc.ConnectRead3',0x407128:'Enc.StartWrite',0x407154:'Enc.StartRead',
 0x40716c:'Enc.Stop',0x4071e8:'Enc.Unlock',0x426484:'Develop.ConnectWrite5',
 0x4265ec:'Develop.ConnectRead3',0x42c838:'Develop.ConnectRead5',
 0x42cb04:'Develop.ConnectWrite3',
}
def checked_rom():
    image=(ROOT/'private/rom/ROM1.BIN').read_bytes()
    row=next(x for x in json.loads((ROOT/'private/organization/s19-tests/rom-manifest.json').read_text(encoding='utf-8-sig')) if x['Path'].endswith('ROM1.BIN'))
    if len(image)!=1<<24 or hashlib.sha256(image).hexdigest().upper()!=row['SHA256']:
        raise ValueError('Different local ROM1. These observation points apply only to this 700D.115 dump.')
    return image
def coverage(folder):
    checked_rom()
    (folder/'points.txt').write_text(''.join(f'{BASE+offset:x} {name}\n' for offset,name in POINTS.items()))

def main():
    rom=checked_rom()
    if not __debug__: raise SystemExit('Enable checks (remove -O).')
    symbols={k:int(v,16) for v,k in (ln.split() for ln in
        (ROOT/'build/700D.115-s28/ML/modules/700D_115.sym').read_text().splitlines() if ln.strip())}
    def u(p):return struct.unpack_from('<I',rom,p)[0]
    def expect(p,w):
        assert u(p)==w, f'Unexpected opcode at ROM1 + {p:x}'
    def dest(p,op=0xeb):
        x=u(p)
        assert x>>24==op,f'Expected A32 branch at {p:x}'
        return (BASE+p+8+4*((x&0xffffff)-(0x1000000 if x&0x800000 else 0)))&0xffffffff
    def bl(p,t):
        target=symbols[t] if isinstance(t,str) else BASE+t
        assert dest(p)==target, f'Call mismatch at {p:x}: {t}'
    def offset_adr(p):
        x=u(p)
        assert x&0x0fff0000 in (0x028f0000,0x024f0000),hex(p)
        rot=((x>>8)&15)*2
        imm=((x&255)>>rot|((x&255)<<(32-rot)))&0xffffffff
        return p+8+(imm if x&0x00800000 else -imm)
    def literal(p):
        x=u(p)
        assert x&0x0f7f0000==0x051f0000,hex(p)
        return u(p+8+(x&4095)*(1 if x&0x00800000 else -1))
    def check_adr(p,prefix):
        addr=offset_adr(p)
        assert rom[addr:].startswith(prefix.encode()),(hex(p),hex(addr))
    print('PASS local ROM1 matches prior 700D.115 archive, S28 symbols loaded')
    # Direct PC-relative message links, not coincidental ASCII proximity.
    for p,s in [
        (0x400354,'[DecJpgPs] _RequestPass(DECODE)'),
        (0x400414,'[DecJpgPs] RequestDecodeJpeg Before Lock'),
        (0x400430,'[DecJpgPs] RequestDecodeJpeg After Lock'),
        (0x400784,'[DecJpgPs] CancelDecodeJpeg'),
        (0x400928,'[DecJpgPs]![[ERROR]](%d) ReleasePathResources'),
        (0x400fa4,'[DecJpgPs] UpdateParameterDecodeJpeg'),
        (0x4010e4,'[DecJpgPs] ResumeDecodeJpeg'),
        (0x4014dc,'[DecJpgPs] RequestDivReadDecodeJpeg'),
        (0x401620,'[DecJpgPs] RequestDecodeJpegForDivRead'),
        (0x406d60,'[EncJpgPs] RequestEncodeJpeg'),
        (0x406f8c,'./PlayBack/EncodeJpegPass.c'),
        (0x4263c4,'RequestEncodeJpeg frontAbort'),
        (0x42c6ec,'DEC RequestDecodeJpeg'),
        (0x1657e0,'sasEncodeJpeg'),
        (0x1659d4,'sasEncodeJpeg Complete'),
        (0x165a9c,'sasEncodeJpeg DCF Resize Complete'),
        (0x165c80,'sasEncodeJpeg DCF Encode Complete'),
        (0x432d88,'Dp_YuvToJpeg()'),
        (0x5a145c,'Dp_ExecuteJpegEncoding()'),
        (0x5a1844,'Dp_JpegToYuvNew()'),
        (0x23a858,'[ImgPlyDr] StartEncodeJpeg'),
        (0x23a89c,'[ImgPlyDr]   JpgAdd:'),
        (0x23ab4c,'ERR_ID_JPEG_TIMEOUT'),
        (0x23ab94,'ERR_ID_JPEG_IC_ERROR')]:
        check_adr(p,s)
    print('PASS 24 cross-references to JPEG stages, direct print, art and error handling')
    # Two sets of initialization constants in call-preserved register pairs.
    # STRD [sp,#24] and r0=sp+4 mean 20 and 24 bytes from the input.
    for name,reg,r,w,load1,load2,calls in [
        ('Playback',6,25,18,0x3c5adc,0x3c5ae0,[
            (0x3c5aec,0x3c5af0,0x3c5b00,0x400044),
            (0x3c5b14,0x3c5b18,0x3c5b24,0x406a54)]),
        ('Develop',4,13,20,0x35ed34,0x35ed48,[
            (0x35ed7c,0x35ed90,0x35ed98,0x42c538),
            (0x35edb4,0x35edc8,0x35edcc,0x426020)])]:
        expect(load1,0xe3a00000|reg<<12|r)
        expect(load2,0xe3a00000|(reg+1)<<12|w)
        for store,arg,call,target in calls:
            expect(store,0xe1cd01f8|reg<<12)
            expect(arg,0xe28d0004)
            bl(call,target)
        print(f'PASS {name} shared decode / encode channel arguments R{r} W{w}')
    for src,reg,key,fields,lits in [
         (0x400084,5,0x400064,[128,132],[0x400058,0x400350,0x4006a4,0x400fb4,0x4014d0,0x401614]),
         (0x406a84,1,0x406a60,[56,60],[0x406a64,0x406d30,0x407170]),
         (0x42c578,5,0x42c558,[80,84],[0x42c54c,0x42c728,0x42c9f0]),
         (0x4260b8,5,0x426098,[60,64],[0x426038,0x426394])]:
        bl(key,'CreateResLockEntry')
        assert len({literal(p) for p in lits})==1
        for j,field in enumerate(fields):
            expect(src+8*j,0xe5940000|20+4*j)
            expect(src+8*j+4,0xe5800000|reg<<16|field)
    for p,words in [
        (0x4006a8,[0xe5901080,0xe5801058,0xe5901088,0xe5801060,0xe5901084,0xe580105c]),
        (0x401668,[0xe5940080,0xe5840058,0xe5940088,0xe5840060,0xe5940084,0xe584005c])]:
        for i,op in enumerate(words):expect(p+4*i,op)
    # Check the resource identifiers separately from channel-selection stores.
    # ML: src/edmac.c maps physical channel to lock index, and
    # modules/silent/lossless.c names the high half for RD/WR connections.
    expect(0x3c5b04,0xe2490fe1)   # secondary list relative to r9
    expect(0x3c5b08,0xe98d0241)   # pushes the base and count together
    assert (u(0x3c5ac4),u(0x3c5adc),u(0x35ed70),u(0x35eda8))==(
            0xe3a00021,0xe3a06019,0xe3a0001d,0xe3a0001f)
    locks=[]
    for p,adjust,n,tail in [
            (0x3c5ab8,0,33,(0x30005,0x20003,0x10007,9)),
            (0x3c5abc,-900,25,(0x30003,0x20005,0x10007,9)),
            (0x35ed64,0,29,(0x30005,0x20003,0x10005,11)),
            (0x35ed9c,0,31,(0x30003,0x20005,0x10005,11))]:
        vector=struct.unpack_from(f'<{n}I',rom,literal(p)-BASE+adjust)
        assert vector[-4:]==tail and len(set(vector))==n
        locks.append(set(vector))
    overlap=[[len(x&y) for y in locks] for x in locks]
    assert overlap==[[33,23,23,27],[23,25,17,23],[23,17,29,23],[27,23,23,31]]
    assert len(set.intersection(*locks))==17
    print('PASS route/channel lock IDs. Pairwise overlaps (play dec/enc, develop dec/enc)',overlap)
    print('PASS 17 shared identifiers across all four tables. Different EDMAC pairs do not imply independent engines.')
    print('PASS four channel tables and resource-lock creation, normal and DivRead channel selection')
    for name,read,write,slot,rc,wc in [
       ('Playback.Dec',0x400640,0x40109c,88,5,3),
       ('Playback.Div',0x4015bc,None,88,5,None),
       ('Playback.Enc',0x406ff4,0x406e6c,56,3,5),
       ('Develop.Dec',0x42c838,0x42cb04,80,5,3),
       ('Develop.Enc',0x4265ec,0x426484,60,3,5)]:
        for pos,field,mode,k in [(read,slot,'Read',rc),(write,slot+4,'Write',wc)]:
            if pos is None: continue
            expect(pos-8,0xe5940000|field)
            expect(pos-4,0xe3a01000|k)
            bl(pos,'Connect'+mode+'EDmac')
        print('PASS',name,'read route',rc,'write route',wc if wc else 'not inferred from this entry')
    for p,t in [
         (0x23947c,0x4006a4),(0x239640,0x4006a4),
         (0x40042c,'take_semaphore'),(0x40091c,'UnLockEngineResources'),
         (0x401090,'SetEDmac'),(0x401144,'StartEDmac'),(0x401394,'AbortEDmac'),
         (0x401540,'LockEngineResources'),(0x406d80,'LockEngineResources'),
         (0x407128,'StartEDmac'),(0x407154,'StartEDmac'),(0x4071e8,'UnLockEngineResources'),
         (0x4263e4,'LockEngineResources'),(0x426694,'StartEDmac'),(0x4267f0,'UnLockEngineResources'),
         (0x23aadc,0x406aa8),(0x23ab04,0x406d2c),(0x23ab3c,0x40716c),
         (0x165974,0x4260e4),(0x165984,0x426390),(0x165990,'take_semaphore'),
         (0x165998,0x426774),(0x165c50,0x4260e4),(0x165c60,0x426390),
         (0x165c6c,'take_semaphore'),(0x165c70,0x426774)]:
        bl(p,t)
    for block in range(2):
        for k,kind in enumerate(['Complete','Abort','Pop']):
            bl(0x406dc4+48*block+16*k,'RegisterEDmac'+kind+'CBR')
            bl(0x4071b0+24*block+8*k,'UnregisterEDmac'+kind+'CBR')
    print('PASS separate input/output callbacks, abort, pop, release and two sasEncodeJpeg request/wait/finish call sites')
    # The Direct Print path does not call a trivial synchronous JPEG routine.
    bl(0x432d98,0x5a1438)
    for call,fn,opcode,entry,result in [
            (0x5a153c,0x23b6f0,7,0x23b450,0x23a840),
            (0x5a17f0,0x23b660,1,0x23b420,0x239510)]:
        bl(call,fn)
        expect(fn+8,0xe3a03000|opcode)
        bl(fn+16,0x2391b4)
        expect(0x2391d0,0xe1a07003)
        expect(0x239328,0xe8840082)
        expect(0x23b2b0,0xe5904004)
        expect(0x23b3cc,0x308ff104)
        assert dest(0x23b3d4+4*opcode,0xea)==BASE+entry
        bl(entry,result)
        print('PASS Direct Print message and image driver switch candidates',opcode)
    # Field labeled Qscal in the debug print, plus the bounds and retry edge.
    for k,x in enumerate([0xe5940038,0xe3500001,0x9a000002,0xe3500062,0x93100001]):
        expect(0x23a940+4*k,x)
    expect(0x23a890,0xe5943038)
    expect(0x23abd0,0xe2555001)
    assert dest(0x23ac10,0xea)==BASE+0x23aae8
    assert dest(0x23ab54)==dest(0x23ab98)
    print('PASS Qscal field tests, limit on output, retry branch, independent timeout and JPEG error exits')
    # Strings near an embedded Eeko unit are not ARM service exports.
    for name in ['EekoJpCore.c','JpCoreDecodeBaselineComplete','JpCoreEncodeComplete']:
        assert name.encode()+b'\0' in rom[0x87b7e4:0x87b880]
        assert name not in symbols
    for k in ['RequestDecodeJpegForDivRead','Dp_YuvToJpeg','StartYuvToJpegPath','RequestEncodeJpeg']:
        assert k.encode() in rom and k not in symbols
    # The ML shadow reader is different from a direct read of the mux in QEMU.
    from_sym=symbols['shamem_read']-BASE
    assert [u(from_sym+k) for k in range(4,28,4)]==[
        0xe1a00700,0xe5911008,0xe1a00720,0xe1800001,0xe5900000,0xe12fff1e]
    print('PASS shamem_read takes low 18 bits and reads Canon shadow')
    print('PASS Eeko diagnostic names found but no matching callable exports')
    print('PASS static analysis. References and call sites do not establish a usable camera ABI.')
if __name__=='__main__':main()
