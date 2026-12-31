"""Decode local JP29 v2 and S29.1 v3 recordings. Standard library only, no writes to card."""
from pathlib import Path
import argparse,struct,sys,json,re,os
from collections import Counter
FIELDS="""tag version size mode period limit start span reason ticks on rd wr both odd late
n marks missed cost_sum cost_max gap_max overrun err row_limit mark_limit last_us clk_edges reads rd2 wr2 sum""".split()
LABEL={1:"原厂回放",2:"调整尺寸",3:"创意滤镜",4:"待机对照"}
STOP={1:"到时",2:"返回菜单",3:"缓冲满",4:"负荷保护",5:"定时器失败",6:"无定时中断"}
KEY={24:"PLAY",25:"TRASH",22:"MENU",9:"SET",10:"SET-up",15:"right",16:"left",29:"Q",
     5:"up dial",6:"down dial",12:"up",19:"down",21:"zoom"}
def check(ok,why):
    if not ok: raise ValueError(why)
def digest(data):
    h=2166136261
    for x in data[:124]+data[128:]: h=(h^x)*16777619&0xffffffff
    return h
def size(words):
    n,b,a=words
    # Per src/edmac.c, payload excluding address skips. Describes a configured
    # transfer only, and may be stale, unused, or programmed for capacity.
    return ((n&65535)*(a&65535)+(b&65535))*((n>>16)*((a>>16)+1)+(b>>16)+1)
def direction(row,second):
    _,_,s,i3,i5,o18,i6,o20,*dims=row
    rd,wr,idx,w,off=(32,64,5,o20,6) if second else (2,4,7,o18,0)
    if not s&1 or s&24 or not s&(rd|wr): return
    sources=[c for c,v in [(3,i3),(5,i5),(6,i6)] if v==idx]
    out={3:'decode',5:'encode',6:'copy'}.get(w) if s&wr else None
    inp={3:'encode',5:'decode',6:'copy'}.get(sources[0]) if s&rd and len(sources)==1 else None
    if s&rd and len(sources)>1: kind='ambiguous'
    elif s&rd and s&wr:
        kind='both-'+inp if inp and inp==out else 'unknown-or-conflict'
    elif inp: kind='read-'+inp
    elif out: kind='write-'+out
    else: kind='other'
    return dict(path="R13/W20" if second else "R25/W18",kind=kind,
                read_matches=sources,write_link=w,
                rd_config_bytes=size(dims[off:off+3]) if s&rd else None,
                wr_config_bytes=size(dims[off+3:off+6]) if s&wr else None)
EXTRA="""wait_ms trigger evidence save_wait_ms mem_n mem_missed first_view_ms gui_changes
mem_limit shot_bytes last_key_ms task_sample armed_view trigger_view job_busy min_gap""".split()
MEM="""elapsed tick view point malloc_free allocate_free largest_region ml_bytes ml_blocks
photo_bytes alloc free photo_alloc photo_free job flags""".split()
EVIDENCE=("seen_play","seen_menu","seen_set","job_nonzero","channel_activity","trash_at_idle","permission_checked","unconfirmed","window_expired")
FLAGS=("allowed_to_save","lab_busy","lab_running","lab_paused","lab_shooting","half_shutter","lab_stopping","studio_film_busy")
POINT={1:"before-allocation",2:"armed",3:"begin",4:"periodic",5:"end",6:"before-save"}
TRIGGER={0:"待机",22:"MENU",24:"PLAY",255:"界面变化"}
def resources(data,h,x,warnings):
    start=x["wait_ms"]
    end=start+h["span"]
    ready=end+x["save_wait_ms"]
    e=x['evidence']
    edit=h["mode"] in (2,3)
    check(x["mem_limit"]==80 and x["shot_bytes"]==68800 and 2<=x["mem_n"]<=80,
          "内存记录区规格不符")
    check(start<90000 and 0<x["save_wait_ms"]<90000 and x["task_sample"]==edit and
          x["armed_view"]==0 and x["trigger_view"]<1<<25 and x["last_key_ms"]<=h["span"],
          "触发或保存时间无效")
    check(x["trigger"] in ({0} if h["mode"]==4 else {24,255} if h["mode"]==1 else {22,24,255}),
          "触发事件与场景不符")
    check(e<512 and e&96==96 and bool(e&256)==(h["reason"]==1) and
          bool(e&16)==any(h[k] for k in ("rd","wr","rd2","wr2")), "证据标记不符")
    check(bool(e&128)==(h["reason"]>2 or (h["mode"]!=4 and not e&16) or (edit and not e&4)),
          "覆盖警告与计数不符")
    if h["mode"]!=4:
        check(e&(1 if h["mode"]==1 else 3) and x["first_view_ms"]<=h["span"],"未确认目标界面")
    check(x["min_gap"]<=h["gap_max"]<=0xfffff and h["cost_max"]<=h["cost_sum"] and
          h["late"]<=h["ticks"],"计时字段异常")
    records=[]
    for words in struct.iter_unpack("<16I",data[2240:2240+64*x["mem_n"]]):
        m=dict(zip(MEM,words))
        t=m["elapsed"];p=m["point"]
        check(p in POINT and m["view"]<1<<26 and m["tick"]<=h["ticks"] and
              ((p<=2 and t==0 and not m['tick']) or (p==3 and t==start) or
               (p==4 and start<t<=end) or (p==5 and t==end) or (p==6 and t==ready)),
              "资源记录时序无效")
        if records:
            a=records[-1]
            check(a["tick"]<=m["tick"] and a["elapsed"]<=t and
                  (a["point"]<p or a["point"]==p==4),"资源记录乱序")
        check(m["flags"]<256 and not (m["flags"]&1 and (m["flags"]!=1 or m["job"])),"资源许可标志矛盾")
        m["active_flags"]=[label for bit,label in enumerate(FLAGS) if m["flags"]&1<<bit]
        m["label"]=POINT[p]
        records.append(m)
    check(records[0]["point"]==1 and records[-1]["point"]==6 and
          sum(bool(m["job"]) for m in records)==x["job_busy"] and bool(e&8)==bool(x["job_busy"]),
          "资源边界或作业状态缺失")
    last=records[-1]
    check(last["flags"]&1 and not last["job"] and last["view"]&1<<25 and
          not last["view"]&1<<24 and ((last["view"]>>8)&65535) in (0,2), "保存时不在 ML 菜单或仍忙")
    # Both counters are monotonic modulo 2^32. Scope the default totals
    # to the actual sample window; keep setup costs and re-entry separate.
    a=next((v for v in records if v['point']==3),None)
    b=next((v for v in records if v['point']==5),None)
    totals=None
    if a and b:
        window=[v for v in records if 3<=v['point']<=5]
        totals={k:(b[k]-a[k])&0xffffffff for k in ("alloc","free","photo_alloc","photo_free")}
        for k in ("ml_bytes","ml_blocks","photo_bytes"):
            totals["delta_"+k]=b[k]-a[k]
            totals["peak_"+k]=max(v[k] for v in window)
        for k in ("malloc_free","allocate_free","largest_region"):
            totals["min_"+k]=min(v[k] for v in window)
        if totals["photo_alloc"] or totals["photo_free"] or totals["peak_photo_bytes"]:
            warnings.append("采样窗口检测到 ML 拍摄池占用或操作，计数覆盖多个任务")
    else:
        warnings.append("缺少采样窗口首尾的资源记录，不计算分配增量")
    if x["mem_missed"]: warnings.append("资源探针缺失 %d 次"%x["mem_missed"])
    if e&128:
        warnings.append("未确认目标操作，可能错过关键活动。保存日志不代表已完成编辑" if edit else
                        "未确认完整活动，可能漏过短操作或提前停止")
    if e&256: warnings.append("已达窗口上限，之后的操作未记录")
    if edit and not e&4: warnings.append("编辑期间未观察到 SET，触屏操作也可能没有 SET")
    if edit: warnings.append("编辑使用普通任务约 10 ms 采样，短活动可能漏采")
    return records,totals

def decode(data):
    check(2176<=len(data)<=84096,"长度越界或记录未写完")
    h=dict(zip(FIELDS,struct.unpack_from('<32I',data)))
    check(h['tag']==0x3932504a and h['version'] in (2,3),'不是 JP29 v2/v3')
    v3=h['version']==3
    start,offset=(192,7360) if v3 else (128,2176)
    edit=v3 and h["mode"] in (2,3)
    limit=3000 if edit else 15000
    slots=768 if v3 else 1024
    check(h["n"]<=slots and len(data)>=offset,"采样区长度越界")
    check(h['size']==len(data)==offset+h['n']*80 and h['marks']<=128,'长度与记录数不符')
    check(h['mode'] in LABEL and h['reason'] in STOP and
          (h['period'],h['limit'],h['row_limit'],h['mark_limit'])==(10000 if edit else 2000,limit,slots,128),'未知配置')
    check(h['sum']==digest(data),'校验失败')
    check(h['n']<=h['ticks']<=limit and h['on']<=h['ticks'] and h['reads']<=h['ticks']
          and h['both']<=min(h['rd'],h['wr']) and h['marks']>0,'计数异常')
    marks=[]
    for ms,t,v,k in struct.iter_unpack('<4I',data[start:start+h['marks']*16]):
        check(ms<=h['span']+100 and t<=h['ticks'] and k<=38 and v<1<<26,'标记错误')
        check(not marks or (marks[-1]['tick']<=t and marks[-1]['ms']<=ms),'标记次序不符')
        marks.append(dict(ms=ms,tick=t,key=KEY.get(k,str(k) if k else ''),play=bool(v&1<<24),
                          ml=bool(v&1<<25),state=v&255,mode=(v>>8)&65535))
    rows=list(struct.iter_unpack('<20I',data[offset:]))
    counts=Counter(); obs=[]; unstable=0; prev=0; last_us=0; meta=0
    totals=[0]*7
    config=None
    for j,row in enumerate(rows):
        t,us,s,*values=row
        check(prev<t<=h['ticks'] and (prev or t==1) and last_us<=us<=h['last_us'],'采样顺序异常')
        check(s<128 and (s&1 or s==0),'时钟标记异常')
        n=(rows[j+1][0] if j+1<len(rows) else h['ticks']+1)-t
        check(1<=n<=(20 if edit else 100),'采样间隔异常')
        for u,mask in enumerate((1,2,4,6,8,32,64)):
            if (s&mask)==mask: totals[u]+=n
        if s&24: unstable+=1
        if s&1 and not s&24:
            if config and config!=values: meta+=1
            config=values
        for second in (False,True):
            d=direction(row,second)
            if d:
                counts[d["path"]+" "+d["kind"]]+=1
                obs.append(dict(tick=t,us=us,**d))
        prev=t;last_us=us
    check(not h['ticks'] or rows,'缺少采样')
    check(totals==[h[k] for k in ('on','rd','wr','both','odd','rd2','wr2')],'状态与统计不符')
    warnings=[]
    x={};memory=[];allocation=None
    if v3:
        check(h['ticks'] and marks[0]['ms']==0 and h['reason']!=6,'无有效采样')
        x=dict(zip(EXTRA,struct.unpack_from('<16I',data,128)))
        memory,allocation=resources(data,h,x,warnings)
        x['trigger_label']=TRIGGER[x['trigger']]
        x['evidence_flags']=[label for bit,label in enumerate(EVIDENCE) if x['evidence']&1<<bit]
    elif h['mode']!=4 and not any(m['play'] or m['mode']==2 and m['ms']>500 and not m['ml'] for m in marks):
        warnings.append("旧版窗口未观察到原厂回放或菜单，可能错过操作")
    if h['reason']>2: warnings.append(STOP[h['reason']])
    if h['reason']==4:
        if h['cost_max']>500: warnings.append("单次采样超过 500 微秒")
        if h['ticks']>=64 and h['cost_sum']>100*h['ticks']: warnings.append("平均采样超过 100 微秒")
        if h['odd']>=4: warnings.append("异常状态累计至少四次")
        if h['overrun']>=8: warnings.append("高精度定时器逾期累计至少八次")
    if h['ticks']<2: warnings.append("样本不足，不统计采样间距")
    if not h['on']: warnings.append("全程无可读时钟")
    if h['missed']: warnings.append("按键或界面标记有省略")
    if unstable: warnings.append("排除不稳定快照 %d 条"%unstable)
    if h['span'] and abs(h['last_us']/1000-h['span'])>max(40,h['span']*.02):warnings.append("时钟间隔存在偏差")
    if h['mode']!=4 and not obs:warnings.append("没有稳定活跃快照，不能据此排除硬件活动")
    return dict(label=LABEL[h['mode']],stop=STOP[h['reason']],header=h,markers=marks,observations=obs,
                extra=x,memory=memory,allocation=allocation,diagnostics=warnings,config_changes=meta,counts=dict(counts),snapshots=rows)
def inputs(p):
    if p.is_file(): return [p]
    if (p/'ML/LOGS').is_dir(): p=p/'ML/LOGS'
    return sorted(x for x in p.iterdir() if x.is_file() and re.fullmatch(r'JP[0-9]{6}\.BIN',x.name,re.I))
def main():
    # Windows builds often inherit GBK when piping to PowerShell.
    # Keep Chinese readable; escape unsupported characters in file names.
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            if os.name=="nt" and not stream.isatty() and not os.getenv("PYTHONIOENCODING"):
                stream.reconfigure(encoding="utf-8",errors="backslashreplace")
            else:
                stream.reconfigure(errors="backslashreplace")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',nargs='+',type=Path)
    parser.add_argument('--json',action='store_true')
    args=parser.parse_args()
    result=[];bad=False
    for p in args.source:
        try:
            paths=inputs(p)
            check(paths,"没有找到 JPxxxxxx.BIN")
        except (ValueError,OSError) as e:
            print(p,e,file=sys.stderr);bad=True;continue
        for f in paths:
            try:
                with f.open('rb') as stream:d=decode(stream.read(84097))
            except (ValueError,OSError) as e:
                print(f,e,file=sys.stderr);bad=True;continue
            result.append(dict(file=f.name,**d))
            if not args.json:
                h=d['header']
                print(f"{f.name} {d['label']}  {h['span']/1000:.2f}s  {d['stop']}  时钟可读 {h['on']}/{h['ticks']}  影子配置变化 {d['config_changes']}")
                if d['extra']:
                    x=d["extra"];a=d["allocation"]
                    print(f"  等待 {x['wait_ms']} ms，由{x['trigger_label']}触发。停止后 {x['save_wait_ms']} ms 在 ML 菜单准备保存")
                    if h['ticks']>=2:
                        print(f"  采样间距 {x['min_gap']} 至 {h['gap_max']} 微秒，超期 {h['late']}")
                    cost=f"{h['cost_max']} 微秒" if h["cost_max"] else "未被计时器分辨"
                    print(f"  采样最大耗时{cost}，作业非空闲快照 {x['job_busy']}/{x['mem_n']}")
                    flags=sorted({flag for row in d['memory'] for flag in row['active_flags']})
                    print("  状态位 "+", ".join(flags)+"。分配计数仅覆盖 ML 记账范围，未直接测量佳能资源的申请和释放。")
                    if a:
                        print(f"  采样窗口 ML 分配/释放 {a['alloc']}/{a['free']}，拍摄池 {a['photo_alloc']}/{a['photo_free']}，ML 净变化 {a['delta_ml_bytes']:+} B")
                        print(f"  余量采样最小值 malloc {a['min_malloc_free']} B，AllocateMemory {a['min_allocate_free']} B，最大连续区域 {a['min_largest_region']} B")
                events='  '.join(f"{m['ms']}ms {m['key']}" for m in d['markers'] if m['key'])
                if events: print('  '+events)
                for k,v in sorted(d['counts'].items()): print(' ',k,v,'条快照')
                for w in d['diagnostics']: print('  注意',w)
    if args.json:
        ascii_only=getattr(sys.stdout,'encoding','utf-8').lower() not in ('utf-8','utf8')
        print(json.dumps(result,ensure_ascii=ascii_only,indent=2))
    else:print("仅统计采样线索。标签由操作者指定，不能推断 JPEG 成功、照片数、传输量或硬件耗时。")
    return int(bad)
if __name__=='__main__': sys.exit(main())
