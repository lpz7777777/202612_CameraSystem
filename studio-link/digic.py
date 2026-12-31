"""Read only a completed S32 to S37 device report for the requested handoff."""
import struct
from link_client import guard
SIZE=704
SIZE33=1040
HEAP33=0x81200533
NHEAP=284
ITEM=0x81200532

def unpack(data, seq, build='S32'):
    if build in ('S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39'):
        import sample34
        return sample34.unpack(data,seq,build)
    new=build=='S33'
    guard(build in ('S32','S33') and len(data)==(SIZE33 if new else SIZE),'采样块长度不符')
    keys='magic seq period reason ticks clock unstable odd rd13 wr20 rd25 wr18 rows drops total_us peak_us'.split()
    if new: keys.extend('rd28 wr22 wr21 triple'.split())
    base=len(keys)*4
    h=dict(zip(keys,struct.unpack_from(f'<{len(keys)}I',data)))
    ticks,period,magic=(5000,1000,0x3333504a) if new else (2500,2000,0x3233504a)
    guard(h['magic']==magic and h['period']==period and h['seq']==seq and 0<seq<0x7fffffff
          and h['rows']<=(24 if new else 16) and h['reason'] in (1,2,3,4) and h['clock']<=h['ticks']<=ticks and
          (h['reason']!=1 or h['ticks']==ticks),'采样头或试拍编号不匹配')
    rows=[]
    for i in range(h['rows']):
        t,n,state,route,*dims=struct.unpack_from('<10I',data,base+40*i)
        w,packed=divmod(state,65536)
        r,flags=divmod(packed,256)
        if new:
            end,t=divmod(t,65536)
            guard((r,w) in ((28,22),(28,21),(13,20),(25,18)) and t<=end<=h['ticks'] and
                  n<=end-t+1 and (w!=21 or flags&2),'通道时序无效')
        else:
            guard(not w and r in (13,25),'通道无效')
            w=20 if r==13 else 18
        guard(0<t<=h['ticks'] and 0<n<=h['ticks'] and flags in (1,2,3),'通道采样无效')
        route3,route5,route6,out=route.to_bytes(4,'little')
        entry=dict(first_tick=t,samples=n,read=r,write=w,rd=bool(flags&1),wr=bool(flags&2),
                   shadow=[route3,route5,route6,out],
                   read_dims=[(a&65535,a>>16) for a in dims[:3]],
                   write_dims=[(a&65535,a>>16) for a in dims[3:]])
        if new:entry.update(last_tick=end)
        rows.append(entry)
    guard(not any(data[base+40*h['rows']:]),'采样保留区未清零')
    if new:
        guard(all(h[k]<=h['clock'] for k in keys[8:12]+keys[16:]) and
              h['triple']<=min(h['rd28'],h['wr21'],h['wr22']),'计数异常')
        for side,channels in [('read',(13,25,28)),('write',(18,20,21,22))]:
            for chan in channels:
                bit='rd' if side=='read' else 'wr'
                count=sum(e['samples'] for e in rows if e[side]==chan and e[bit] and
                          not(side=='read' and e['write']==21))
                guard(count<=h[bit+str(chan)],'采样计数冲突')
    return dict(header=h,rows=rows)

def read(session,seq,build='S32'):
    if build in ('S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39'):
        import sample34
        return unpack(session.call(6,ITEM,0,sample34.SIZE),seq,build)
    return unpack(session.call(6,ITEM,0,SIZE33 if build=='S33' else SIZE),seq,build)

def heap(data,seq,before,number):
    guard(len(data)==NHEAP,'小堆记录长度不符')
    h=dict(zip('magic seq before serial start_free end_free mask file'.split(),struct.unpack_from('<8I',data)))
    guard(h['magic']==0x33334853 and h['seq']==seq and 0<seq<0x7fffffff and h['before']==before and
          h['file']==number and number==before%9999+1 and h['mask']&128 and h['mask']<512,'小堆记录不属于本次试拍')
    phases={}
    for i,key in enumerate('handoff canon_done start jpeg_open before_publish after_publish after_raw log idle'.split()):
        values=struct.unpack_from('<7I',data,32+28*i)
        if h['mask']&(1<<i):
            phases[key]=dict(zip('ms small used_count used_peak ml_bytes ml_count ml_peak'.split(),values))
        else:guard(not any(values),'缺失的采样点应为空')
    return dict(header=h,phases=phases)
