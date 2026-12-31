"""Read S35's single, completed Test+ job. No camera paths or addresses."""
import struct
from link_client import guard
ITEM=0x81200535
SIZE=1920

def unpack(data,identity,probe):
    guard(len(data)==SIZE,'S35 报告长度不符')
    a=struct.unpack_from('<32I',data)
    seq,serial,number=(identity[k] for k in ('seq','serial','file'))
    guard(a[:4]==(0x35355053,seq,serial,number) and 0<seq<0x7fffffff and serial and 1<=number<=9999
          and a[15]==1 and not a[14] and not any(a[23:]),'S35 任务或版本不匹配')
    flags,fail=a[4:6]
    mask,tick,refs=a[6:9],a[9:12],a[12:14]
    guard(flags<64 and fail<128 and all(m<256 and (m&(m+1))==0 for m in mask)
          and all(v<65536 for v in refs) and all(bool(k)==bool(m) and k<=5000 for k,m in zip(tick,mask))
          and (not mask[0] or flags&1) and (not mask[1] or flags&3==3)
          and (not mask[2] or flags&28==28),'S35 像素采样未通过校验')
    # An idle observation can time out before any Canon buffer was seen.
    # Never archive a later frame's RGB reference under that empty window.
    guard(any(mask) or not any(refs),'S35 未采到原厂像素，参考点不归入本次观测。')
    guard(probe or not (any(a[4:14]) or any(data[128:])),'普通任务混入像素记录')
    grid=list(struct.unpack_from('<256I',data,128))
    for start,n,m in zip((0,64,128),(8,8,16),mask):
        for i in range(8):
            if not m&(1<<i):guard(not any(grid[start+i*n:start+i*n+n]),'未采样的通道区非空')
    ref=[]
    for i,m in enumerate(refs):
        rgb=data[1152+i*384:1152+(i+1)*384]
        for j in range(16):
            if not m&(1<<j):guard(not any(rgb[24*j:24*j+24]),'参考图缺测行非空')
        ref.append([list(rgb[j:j+3]) for j in range(0,384,3)])
    cache={}
    for name,v in zip('boot local handoff canon_done log idle live'.split(),a[16:23]):
        cache[name]=None if v==0xffffffff else [v&65535,v>>16]
    return dict(version=1,seq=seq,serial=serial,file=number,flags=flags,fail=fail,
                mask=list(mask),tick=list(tick),refmask=list(refs),yuv=grid,ref=ref,cache=cache)

def read(session,identity,probe):
    return unpack(session.call(6,ITEM,0,SIZE),identity,probe)
