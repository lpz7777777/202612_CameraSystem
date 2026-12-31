"""Studio 700D S34 compact telemetry. CLI is read only and never authorizes capture."""
import json
import struct
from link_client import guard

HEAP=0x81200534
SIZE=3200
FIELDS=('small used_count used_bytes suite_count suite_bytes chunk_count chunk_bytes '
        'other_count other_bytes free_count max_free other_le40 other_48 other_56 other_64_80 flags').split()
PHASES='boot local handoff canon_done log idle live'.split()
GROUPS=((0,16,28,22),(16,26,28,21),(26,32,13,20),(32,56,25,18))

def owners(data,seq=None,before=None,number=None):
    guard(len(data)==592,'小堆分类长度错误')
    h=dict(zip('magic seq before file mask serial version slots'.split(),struct.unpack_from('<8I',data)))
    guard(h['magic']==0x34344853 and h['version']==1 and h['slots']==7 and h['mask']<128,'无效的小堆报告')
    if seq is not None:
        guard(0<seq<0x7fffffff and h['seq']==seq and before==h['before'] and
              h['file']==number==before%9999+1,'小堆报告与试拍不匹配')
    phases={}
    total=None
    for i,name in enumerate(PHASES):
        words=struct.unpack_from('<20I',data,32+80*i)
        if not h['mask']&(1<<i):
            guard(not any(words),'未采样的阶段应为空')
            continue
        ms,serial,file,valid,*v=words
        guard(valid in (0,1) and file<=9999 and (valid or not any(v)),'分类状态无效')
        row=dict(ms=ms,serial=serial,file=file,valid=bool(valid))
        if valid:
            guard(sum(v[3:8:2])==v[1] and sum(v[4:9:2])==v[2] and sum(v[11:15])<=v[7]
                  and v[15]<4 and v[10]<=v[0] and bool(v[9])==bool(v[10])==bool(v[0])
                  and v[1]+v[9]<=640 and all(v[k]%8==0 for k in (0,2,4,6,8,10))
                  and all(24*v[k]<=v[k+1] for k in (3,5,7)) and 24*v[9]<=v[0]<=v[9]*v[10]
                  and 0<v[0]+v[2]<0x40000 and total in (None,v[0]+v[2]),'小堆计数不自洽')
            total=v[0]+v[2]
            row.update(zip(FIELDS,v))
        phases[name]=row
    return dict(header=h,phases=phases)

def account(report):
    """Correlate only complete, consecutive jobs. Never infer a button from slot 1."""
    h,p=report['header'],report['phases']
    if h['seq']==0:
        a,b=p.get('boot'),p.get('local')
        if not (a and b and a['serial']==0 and b['serial']==1 and b['file']==a['file']%9999+1):
            return None
        key='boot_to_first_job'
    else:
        a,b=p.get('handoff'),p.get('canon_done')
        if not (a and b and b['serial']==h['serial']==a['serial']+1 and a['file']==h['before']
                and b['file']==h['file']==a['file']%9999+1):
            return None
        key='handoff_to_canon_done'
    if not (a['valid'] and b['valid']):return None
    v={k:b[k]-a[k] for k in FIELDS}
    names=('suite','chunk','other')
    counts=[v[k+'_count'] for k in names]
    extra=[v[k+'_bytes']-n*size for k,n,size in zip(names,counts,(40,56,64))]
    fits=(counts[0]==counts[2]==v['other_64_80']==3 and counts[1]>=3
          and not any(v[k] for k in ['other_le40','other_48','other_56','flags'])
          and all(0<=e<=16*n and e%8==0 for e,n in zip(extra,counts)))
    last=p.get('idle')
    after=None
    if last and last['valid'] and last['file']==b['file'] and last['serial']==b['serial']:
        after=b['small']-last['small']
    return dict(interval=key,number=b['file'],native_bytes=-v['small'],counts=counts,
                compatible_with_cache=bool(fits),extra_bytes=sum(extra) if fits else None,
                canon_done_to_idle=after)

def read(session,*identity):
    report=owners(session.call(6,HEAP,0,592),*identity)
    report['accounting']=account(report)
    return report

def signed(n,bits):
    return ((n+(1<<(bits-1)))%(1<<bits))-(1<<(bits-1))

def unpack(data,seq,build='S34'):
    recent=build in ('S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39')
    guard(recent or build=='S34','未知的报告版本')
    guard(len(data)==SIZE,'S34 采样块长度错误')
    raw=struct.unpack_from('<32I',data)
    keys=('magic seq period reason ticks clock unstable odd rd13 wr20 rd25 wr18 rows drops '
          'total_us peak_us rd28 wr22 wr21 triple').split()
    h=dict(zip(keys,raw))
    loss,last,changes=raw[20:24],raw[24:27],raw[27:30]
    ticks=h['ticks']
    h.update(loss=list(loss),last7=list(last),changes7=list(changes),samples7=raw[30],details=raw[31])
    guard(raw[:3]==(0x3533504a if recent else 0x3433504a,seq,1000) and 0<seq<0x7fffffff and h['reason'] in (1,2,3,4)
          and (h['reason']!=1 or ticks==5000) and h['clock']<=ticks<=5000
          and h['rows']<=56 and sum(loss)==h['drops'] and h['details']<32
          and all(x<=h['clock'] for x in raw[7:12]+raw[16:20]+loss+(raw[30],))
          and h['triple']<=min(h['rd28'],h['wr21'],h['wr22'])
          and all(t<=ticks and c<=raw[30] and (not t or c) for t,c in zip(last,changes)),
          'S34 采样头不符')
    rows=[]
    # S35 reserves W21 single and dual activity separately.
    groups=((0,12,28,22),(12,24,28,21),(24,28,28,21),(28,34,13,20),(34,56,25,18)) if recent else GROUPS
    for lo,hi,r,w in groups:
        gap=False
        for i in range(lo,hi):
            u=struct.unpack_from('<13I',data,128+52*i)
            if not u[1]:
                guard(not any(u),'空行残留数据')
                gap=True
                continue
            t,n,state,route,*dims=u[:10]
            rf,wf,edge=u[10:]
            flags=state&255
            end,t=divmod(t,65536)
            guard(not gap and (state>>8)==(w<<8|r) and flags in (1,2,3) and
                  0<t<=end<=ticks and n<=end-t+1 and (w!=21 or flags&2),'S34 通道时序不符')
            if recent and w==21:guard((flags==3)==(lo==24),'W21 分组错误')
            shadow=list(route.to_bytes(4,'little'))
            guard((flags&1 or not any(dims[:3]+[rf,edge]+shadow[:3])) and
                  (flags&2 or not any(dims[3:]+[wf,shadow[3]])),'未激活通道含有数据')
            mask,when=divmod(edge,65536)
            guard(not edge or (r==25 and 0<mask<8 and 0<when<=t and
                  all(shadow[j]==7 and changes[j] for j in range(3) if mask&(1<<j))),'通道路由变化不符')
            rows.append(dict(first_tick=t,last_tick=end,samples=n,read=r,write=w,
                 rd=bool(flags&1),wr=bool(flags&2),shadow=shadow,rflags=rf,wflags=wf,
                 read_dims=[(v&65535,v>>16) for v in dims[:3]],write_dims=[(v&65535,v>>16) for v in dims[3:]],
                 edge_tick=when,edge_links=[k for j,k in enumerate((3,5,6)) if mask&(1<<j)]))
    guard(len(rows)==h['rows'],'行数不一致')
    for side,bit,channels in [('read','rd',(13,25,28)),('write','wr',(18,20,21,22))]:
        for channel in channels:
            count=sum(x['samples'] for x in rows if x[side]==channel and x[bit] and
                      not (side=='read' and x['write']==21))
            guard(count<=h[bit+str(channel)],'计数冲突')
    details={}
    for i,ch in enumerate((28,22,21,25,18)):
        c,t,flags,*off=struct.unpack_from('<8I',data,3040+32*i)
        if h['details']&(1<<i):
            guard(c==ch and 0<t<=ticks,'非法通道详情')
            details[str(c)]=dict(tick=t,flags=flags,raw=off,
                offsets=dict(zip(('off1b','off2b','off1a','off2a','off3'),
                                 [signed(x,b) for x,b in zip(off,(19,32,19,32,32))])))
        else:
            guard(not any([c,t,flags]+off),'未采集的偏移应为空')
    return dict(header=h,rows=rows,details=details)

if __name__=='__main__':
    import remote
    with remote.connection('wpd') as session:
        s=session.status()
        guard(s['build'] in ('S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39') and s.get('lab')==3 and not s['busy'],'请检查机身版本、授权和队列')
        print(json.dumps(read(session),indent=2))
