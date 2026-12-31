#!/usr/bin/env python3
"""S37.1 vs S37. Read previous data without changing the earlier report."""
from pathlib import Path
import sys
from statistics import mean,median
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'s37/io'))
import field

def main():
    field.GROUPS={'S37':('s37',3237,9999),'S37.1':('s37a',3237,9999)}
    samples=field.collect()
    for r in samples:
        if r['ex'] and r['ex'][1:]==(5.6,6400,18):
            r['why']=[e for e in r['why'] if e!='曝光或焦距不同']
    doc=['# 固定工作区实机对照','',
         '沿用 S37 的原始任务读取和逐张核对。按版本、实测曝光与探针状态分组。以 18 mm、f/5.6、ISO 6400、胶片 8 作为主对照，分列各快门速度与合计，不删慢张。缺失成片或曝光不匹配的记录仍展示在下表。',
         '','|编号|版本|模式|曝光秒|可用/连续 KiB|缓冲页|对齐写/全部|慢读/慢写/慢复核|最慢读/写 ms|生成 s|复核 s|CR2 s|显影 s|主对照|',
         '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for r in samples:
        j=r['task']; c=j['cr30']; q=j.get('cr37'); a=j['crpart']
        if not q:
            r['why'].append('缺 cr37')
            continue
        link=f"[{r['number']}](../../../studio-link/samples/{r['source']}/task.json)"
        ex=f"{r['ex'][0]:.5f}" if r['ex'] else '—'
        doc.append(f"|{link}|{r['build']}|{r['probe']}|{ex}|{c['free_kib']}/{c['region_kib']}|{j['batch']}|"
                   f"{q['aligned_writes']}/{q['build_writes']}|{q['read_slow']}/{q['write_slow']}/{q['check_slow']}|"
                   f"{q['read_max_us']/1000:.1f}/{q['write_max_us']/1000:.1f}|{a['copy_ms']/1000:.3f}|"
                   f"{a['verify_ms']/1000:.3f}|{j['rawms']/1000:.3f}|{j['total']/1000:.3f}|{'、'.join(r['why']) or '纳入'}|")
    doc+=['','## 同条件均值和中位数','',
          '|曝光秒|模式|版本|张数|对齐比例|生成均值 s|复核均值 s|CR2 均值 s|显影均值 s|显影中位 s|显影最大 s|',
          '|---|---|---|---|---|---|---|---|---|---|---|']
    for shutter in [None]+sorted({r['ex'][0] for r in samples if r['ex']}):
        label=f'{shutter:.5f}' if shutter else '合计'
        for mode in ('普通','探针'):
            for build in field.GROUPS:
                rows=[r['task'] for r in samples if r['probe']==mode and r['build']==build and not r['why'] and (shutter is None or r['ex'][0]==shutter)]
                if not rows:continue
                times=[j['total']/1000 for j in rows]
                requests=sum(j['cr37']['build_writes'] for j in rows)
                rate=sum(j['cr37']['aligned_writes'] for j in rows)/requests if requests else 0
                doc.append(f"|{label}|{mode}|{build}|{len(rows)}|{rate:.2%}|{mean(j['crpart']['copy_ms'] for j in rows)/1000:.3f}|"
                           f"{mean(j['crpart']['verify_ms'] for j in rows)/1000:.3f}|{mean(j['rawms'] for j in rows)/1000:.3f}|"
                           f"{mean(times):.3f}|{median(times):.3f}|{max(times):.3f}|")
    doc+=['','慢请求阈值为 20 ms。对齐比例按写入请求次数加权。不同拍摄时刻可能有内容、文件大小和存储卡负载差异，小样本仅描述本轮表现。','']
    if not any(r['build']=='S37.1' for r in samples):doc+=['尚未取得 S37.1 实机数据。','']
    dest=field.RESULTS/'s37a-tests/io/field.md'
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text('\n'.join(doc),encoding='utf8')
    print(dest,len(samples),'samples')

if __name__=='__main__':main()
