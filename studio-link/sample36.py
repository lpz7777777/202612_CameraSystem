"""S36 Test+ JPEG lifecycle. Intervals are observed ticks, never proof of IRQ drain."""
import struct
from link_client import guard
ITEM=0x81200536
SIZE=1056
NAMES=('R28 W22 W21 R25 W18 gated unknown encode_cb decode_cb decoder_resource '
       'writer_start decoder_started cancel w18_callback r25_callback enc8 enc12 enc16 '
       'w22_request w22_control w22_renew w22_callback r28_control r28_callback '
       'jp_defaults w22_pop_renew jp_irq r25_irq w18_irq warm_defaults unknown_encoder_pair').split()
WHY=['就绪','拍摄环境','显影任务','显影运行','队列未空','快门事件','佳能拍摄任务','胶卷切换',
     '发布文件','半按快门','间隔拍摄','传感器清洁','录像中','视频模式','实时取景','取景暂停',
     '回放或拍后预览','原厂回放界面','写卡后等待']
def why(s):
    code=s.get('why')
    return WHY[code] if type(code) is int and 0<=code<len(WHY) else '未报告'

def unpack(raw,h,build='S36'):
    extra=build in ('S36.1','S37','S37.1','S38','S38.1','S39')
    guard(extra or build=='S36','不支持的版本')
    nbits=31 if extra else 29
    names=NAMES[:nbits]
    guard(len(raw)==SIZE+64*extra,'时序长度错误')
    block=raw[SIZE:]
    raw=raw[:SIZE]
    guard(len(raw)==SIZE,'S36 时序长度错误')
    magic,seq,count,drops,last,change,accept,reject=struct.unpack_from('<8I',raw)
    ticks=h['ticks']
    guard(magic==0x36334a53 and seq==h['seq'] and seq and (count==0)==(ticks==0) and
          count<=128 and (not drops or count==128) and count+drops<=ticks<=5000 and
          last < 1<<nbits and 0<=change<=ticks and bool(change)==bool(accept) and
          accept+reject<=ticks and (not accept or accept<=ticks-change+1),'S36 时序头错误或过期')
    events=[]
    total=[0]*nbits
    pos=0
    prev=None
    def add(mask,n):
        for i in range(nbits):
            if mask>>i&1: total[i]+=n
    for t,m in struct.iter_unpack('<II',raw[32:32+8*count]):
        guard(pos<t<=ticks and (pos or t==1) and m!=prev and m<1<<nbits and
              (m&127<=31 or (m&127) in (32,64)) and
              ((m>>7)&3)!=3 and (not m&(1<<20|1<<25) or m&(1<<19)) and
              (m&(1<<20|1<<25))!=(1<<20|1<<25),'S36 时序顺序或状态错误')
        if pos:add(prev,t-pos)
        pos,prev=t,m
        events.append(dict(tick=t,mask=m,names=[v for i,v in enumerate(names) if m>>i&1]))
    guard(not any(raw[32+count*8:]) and (drops or (prev or 0)==last),'S36 保留区或末状态错误')
    if pos:add(prev,1 if drops else ticks-pos+1)
    if not drops and not total[6] and total[5]+h['clock']==ticks:
        for name,amount in zip(['rd28','wr22','wr21','rd25','wr18'],total):
            guard(amount==h[name],'S36 双份通道计数不一致')
    counters=[]
    overflow=0
    if extra:
        length,overflow=struct.unpack_from('<II',block)
        guard(length<=7 and length+overflow<=ticks and (not overflow or length==7) and not any(block[8+8*length:]),'计数器越界')
        old=0
        for t,n in struct.iter_unpack('<II',block[8:8+8*length]):
            guard(old<t<=ticks and 0<n<0x4000000,'机身编码计数异常')
            counters.append((t,n))
            old=t
    return dict(counters=counters,counter_drops=overflow,seq=seq,ticks=ticks,reason=h['reason'],events=events,final=last,
                sampled_ticks=dict(zip(names,total)),summary=dict(edges=count,drops=drops,
                change=change,accepted=accept,rejected=reject,encode_cb=total[7],decode_cb=total[8],
                irq=total[26],gated=total[5],unknown=total[6]))
def read(session,h,build="S36"):
    return unpack(session.call(6,ITEM,0,SIZE+64*(build in ("S36.1","S37","S37.1","S38","S38.1","S39"))),h,build)
