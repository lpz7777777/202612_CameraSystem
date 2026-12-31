#!/usr/bin/env python3
"""Offline S37 timing report. Never opens the camera or a card."""
import json
import re
from pathlib import Path
from statistics import mean,median

ROOT=Path(__file__).resolve().parents[3]
SAMPLES=ROOT/'private/studio-link/samples'
RESULTS=ROOT/'private/organization'
REPORT=RESULTS/'s37-tests/io/field.md'
GROUPS={'S36':('s36',3230,3232),'S36.1':('s36a',3233,3236),'S37':('s37',3237,9999)}
REFERENCE=(0.025,5.6,6400,18)
def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def exposure(test,num,jpeg):
    log=test/f'pair{num}.log'
    if log.is_file():
        match=re.search(r'Exposure, aperture, ISO, focal length (\[.*?\])',log.read_text(encoding='utf-8-sig'))
        if match:
            return tuple(float(n) for n in json.loads(match.group(1).replace("'",'"')))
    if jpeg.is_file():
        try:
            from PIL import Image
        except ImportError:
            return None
        with Image.open(jpeg) as image:
            exif=image.getexif().get_ifd(0x8769)
            if all(tag in exif for tag in (33434,33437,34855,37386)):
                return tuple(float(exif[tag]) for tag in (33434,33437,34855,37386))
    return None

def collect():
    rows=[]
    for path in sorted(SAMPLES.glob('*/task.json')):
        before=path.with_name('before.json')
        if not before.exists():continue
        b=load(before)
        build=b['build']
        if build not in GROUPS:continue
        case,lo,hi=GROUPS[build]
        j=load(path)['task']
        match=re.fullmatch(r'IMG_(\d{4})\.JPG',j['photo'])
        if not match:continue
        n=int(match.group(1))
        if not lo<=n<=hi:continue
        test=RESULTS/(case+'-tests')
        photo=test/f'post{n}'/j['photo']
        cr=photo.with_suffix('.CR2')
        ex=exposure(test,n,photo)
        p=path.parent
        pix=load(p/'pixels.json') if (p/'pixels.json').exists() else {}
        probe='探针' if (p/'digic.json').exists() or any(pix.get('mask',[])) else ('普通' if 'mask' in pix else '待确认')
        native=load(p/'native.json') if (p/'native.json').exists() else {}
        phases=native.get('phases',{})
        def small(key):
            v=phases.get(key,{})
            return v.get('small') if v.get('valid') else None
        why=[]
        if b['file']!=n-1:why.append('编号不连续')
        if j['code']!='E00' or (j['state'],j['pct'],j['raw'],j['paired'])!=(3,100,1,1):
            why.append('任务未完整成功')
        if j['film']!=8:why.append('胶片不同')
        if ex!=REFERENCE:why.append('曝光待核' if not ex else '曝光或焦距不同')
        if probe=='待确认':why.append('缺探针记录')
        if build=='S37' and not j.get('cr37'):why.append('缺 cr37')
        if j.get('cr37'):
            q=j['cr37']
            if q['aligned_writes']>q['build_writes'] or q['read_slow']>q['build_reads'] or q['write_slow']>q['build_writes'] or q['check_slow']>q['verify_reads']+q['verify_targets']:
                why.append('I/O 计数异常')
        if photo.exists() and photo.stat().st_size!=j['wr']:why.append('JPEG 大小不符')
        if native and native['header']['file']!=n:why.append('内存记录串号')
        if any(r['number']==n for r in rows):raise ValueError(f'重复的实机照片编号 {n}')
        rows.append(dict(number=n,build=build,probe=probe,why=why,source=p.name,task=j,
                 ex=ex,cr_bytes=cr.stat().st_size if cr.exists() else None,
                 heap=[small(k) for k in ('handoff','canon_done','idle')]))
    return rows

def report(rows):
    out=['# S37 机内显影实测','',
         '按 task.json 和拍摄前的版本号选样。S36 为 3230～3232，S36.1 为 3233～3236，S37 从 3237 开始。每个目录仅取本次任务，不重复统计轮转日志中的旧照片。',
         '普通与探针分表对照。基线合并 S36、S36.1，保留各自的逐张数据。对照要求胶片 8、18 mm、f/5.6、ISO 6400、1/40 秒且配对成功。相同设置无法证明场景完全一致。未匹配的照片仍列在明细里。所有合格样本包含慢张，等待与重试也保留。','']
    if not any(r['build']=='S37' for r in rows):out+=['**尚无 S37 实机样本。** 以下只有历史参照，无法判断 S37 的实机提速。','']
    def table(title,head,body):
        out.extend(['## '+title,'','| '+' | '.join(head.split())+' |','|'+'---|'*len(head.split())])
        for rr in body:
            assert len(rr)==len(head.split())
            out.append('| '+' | '.join('—' if x is None else str(x) for x in rr)+' |')
        out.append('')
    def sec(x):return f'{x/1000:.3f}'
    def us(x):return f'{x/1e6:.3f}'
    def mb(x):return f'{x/1048576:.2f}' if x else '—'
    def join(seq):return ' / '.join('—' if x is None else str(x) for x in seq)
    def mean_ms(g,f):return mean(f(r['task']) for r in g)
    metrics={'生成':lambda j:j['crpart']['copy_ms'],'复核':lambda j:j['crpart']['verify_ms'],
             'CR2':lambda j:j['rawms'],'显影':lambda j:j['total'],'含排队':lambda j:j['elapsed_ms']}
    summary=[];changes=[]
    for mode in ('普通','探针'):
        clean=[r for r in rows if not r['why'] and r['probe']==mode]
        base=[r for r in clean if r['build']!='S37']
        now=[r for r in clean if r['build']=='S37']
        for tag,g in [('S36系列',base),('S37',now)]:
            if not g:continue
            totals=[r['task']['total'] for r in g]
            raw=[r['task']['rawms'] for r in g]
            summary.append([mode,tag,len(g),*[sec(mean_ms(g,f)) for f in metrics.values()],
                sec(median(raw)),sec(max(raw)),sec(median(totals)),sec(max(totals))])
        if base and now:
            for label,f in metrics.items():
                a=mean_ms(base,f);b=mean_ms(now,f)
                med=lambda g:median(f(r['task']) for r in g)
                changes.append([mode,label,len(base),len(now),sec(a),sec(b),sec(a-b),f'{100*(1-b/a):+.2f}%' if a else '—',sec(med(base)-med(now))])
    table('分组耗时，单位秒','模式 版本 张数 生成均值 复核均值 CR2均值 显影均值 含排队均值 CR2中位 CR2最大 显影中位 显影最大',summary)
    if changes:
        table('均值变化，正值表示时间缩短','模式 指标 基线张数 S37张数 基线秒 S37秒 节省秒 节省比例 中位数节省秒',changes)
    else:out+=['暂时没有可按同一模式对比的两组数据。','']
    stage=[];io=[];alloc=[];latency=[];audit=[]
    for r in rows:
        j=r['task'];n=r['number'];a=j['crpart'];c=j['cr30'];t=j['passio'];b=j['crio']
        stage.append([n,r['build'],r['probe'],*[sec(j[k]) for k in ('dec','lut','enc','verify','publish','rawms','wait','queue','total','elapsed_ms')],
                      join(j[k] for k in ('tries','reopen','resume'))])
        size=r['cr_bytes']
        io.append([n,mb(size),*[sec(a[k]) for k in ('prepare_ms','copy_ms','verify_ms','commit_ms')],
            us(t['build_read_us']),us(b['destination_us']),us(t['verify_read_us']),us(b['verify_us']),
            f"{j['maxus']['cr2_io_us']/1000:.1f}",f"{a['copy_ms']*1048576/size:.1f}" if size else None])
        alloc.append([n,join(r['heap']),join(j['alloc'][key] for key in ('before_small','during_small')),
            c['free_kib'],c['region_kib'],j['chunk']//1024,join((j['batch'],c['last_pages'])),
            join((c['build_runs'],c['verify_runs'])),c['stop_mask'],c['trim_mask'],j['ram']['denied']])
        q=j.get('cr37')
        if q:
            latency.append([n,*[q[k] for k in ('build_reads','build_writes','verify_reads','verify_targets','aligned_writes','read_slow','write_slow','check_slow')],
                f"{q['read_max_us']/1000:.2f}",f"{q['write_max_us']/1000:.2f}"])
        audit.append([n,j['code'],j['film'],join(r['ex']) if r['ex'] else None,mb(j['wr']),
             f"[{r['source']}](../../../studio-link/samples/{r['source']}/task.json)",'、'.join(r['why']) or '纳入'])
    table('逐张记录，单位秒','编号 版本 模式 解码 调色 编码 JPEG复核 JPEG发布 CR2 等待 排队 显影 含排队 重试/重开/恢复',stage)
    table('CR2 各阶段耗时，未标明单位的列为秒','编号 MiB 准备 生成 复核 提交 生成读 生成写 复核源 复核目标 最慢单次毫秒 生成毫秒每MiB',io)
    out+=['显影取 total，含排队取 elapsed_ms。CR2 取 rawms，分段取 crpart。四个 I/O 子项已经包含在生成与复核耗时里。文件大小取本地对应成片。','']
    table('分配与回收','编号 小堆拍前/拍后/空闲B 小堆显影前/中B 可用KiB 连续KiB 页KiB 峰值/末页数 生成/复核批次 分配标记 退让标记 拒绝计数',alloc)
    out+=['小堆来自 native.json 的 handoff、canon_done、idle 及显影记录 alloc。连续区为扩充缓冲前的一次读数，无法单独证明发生连续分配。','']
    if latency:
        table('S37 流式请求与长尾，慢请求阈值 20 毫秒','编号 生成读 生成写 复核源 复核目标 64KiB对齐写 慢读 慢写 慢复核 最慢读毫秒 最慢写毫秒',latency)
    table('来源与纳入条件','编号 状态 胶片 秒/光圈/ISO/mm JPEG(MiB) 实机任务 对照状态',audit)
    out+=['模式依据本次 digic.json 或 pixels.json 的采样掩码判定。该报告只比较实测时间和内存。照片内容、RAW 传感器数据及硬件输出由独立验证记录说明。','']
    return '\n'.join(out)

def main():
    rows=collect()
    text=report(rows)
    REPORT.parent.mkdir(parents=True,exist_ok=True)
    REPORT.write_text(text,encoding='utf-8')
    print(REPORT.relative_to(ROOT),len(rows),'samples,',sum(r['build']=='S37' for r in rows),'S37')
if __name__=='__main__':main()
