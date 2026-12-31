"""Decode local JP29 v2 recordings. Standard library only, no writes to card."""
from pathlib import Path
import argparse,struct,sys,json,re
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
def decode(data):
    check(2176<=len(data)<=84096,"长度越界或记录未写完")
    h=dict(zip(FIELDS,struct.unpack_from('<32I',data)))
    check((h['tag'],h['version'])==(0x3932504a,2),'不是 JP29 v2')
    check(h['size']==len(data)==2176+h['n']*80 and h['marks']<=128,'长度与记录数不符')
    check(h['mode'] in LABEL and h['reason'] in STOP and
          (h['period'],h['limit'],h['row_limit'],h['mark_limit'])==(2000,15000,1024,128),'未知配置')
    check(h['sum']==digest(data),'校验失败')
    check(h['n']<=h['ticks']<=15000 and h['on']<=h['ticks'] and h['reads']<=h['ticks']
          and h['both']<=min(h['rd'],h['wr']) and h['marks']>0,'计数异常')
    marks=[]
    for ms,t,v,k in struct.iter_unpack('<4I',data[128:128+h['marks']*16]):
        check(ms<=h['span']+100 and t<=h['ticks'] and k<=38 and v<1<<26,'标记错误')
        check(not marks or (marks[-1]['tick']<=t and marks[-1]['ms']<=ms),'标记次序不符')
        marks.append(dict(ms=ms,tick=t,key=KEY.get(k,str(k) if k else ''),play=bool(v&1<<24),
                          ml=bool(v&1<<25),state=v&255,mode=(v>>8)&65535))
    rows=list(struct.iter_unpack('<20I',data[2176:]))
    counts=Counter(); obs=[]; unstable=0; prev=0; last_us=0; meta=0
    totals=[0]*7
    config=None
    for j,row in enumerate(rows):
        t,us,s,*values=row
        check(prev<t<=h['ticks'] and (prev or t==1) and last_us<=us<=h['last_us'],'采样顺序异常')
        check(s<128 and (s&1 or s==0),'时钟标记异常')
        n=(rows[j+1][0] if j+1<len(rows) else h['ticks']+1)-t
        check(1<=n<=100,'采样间隔异常')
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
    if h['reason']>2: warnings.append(STOP[h['reason']])
    if not h['on']: warnings.append("全程无可读时钟")
    if h['missed']: warnings.append("按键或界面标记有省略")
    if unstable: warnings.append("排除不稳定快照 %d 条"%unstable)
    if h['span'] and abs(h['last_us']/1000-h['span'])>max(40,h['span']*.02):warnings.append("时钟间隔存在偏差")
    if not obs:warnings.append("没有稳定活跃快照，不能据此排除硬件活动")
    return dict(label=LABEL[h['mode']],stop=STOP[h['reason']],header=h,markers=marks,observations=obs,
                diagnostics=warnings,config_changes=meta,counts=dict(counts),snapshots=rows)
def inputs(p):
    if p.is_file(): return [p]
    if (p/'ML/LOGS').is_dir(): p=p/'ML/LOGS'
    return sorted(x for x in p.iterdir() if x.is_file() and re.fullmatch(r'JP[0-9]{6}\.BIN',x.name,re.I))
def main():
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
                print('  '+'  '.join(f"{m['ms']}ms {m['key']}" for m in d['markers'] if m['key']))
                for k,v in sorted(d['counts'].items()): print(' ',k,v,'条快照')
                for w in d['diagnostics']: print('  注意',w)
    if args.json:print(json.dumps(result,ensure_ascii=False,indent=2))
    else:print("仅统计采样线索。标签由操作者指定，不能推断 JPEG 成功、照片数、传输量或硬件耗时。")
    return int(bad)
if __name__=='__main__': sys.exit(main())
