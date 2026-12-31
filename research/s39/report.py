"""Generate an offline, photo-free S39 comparison from camera results."""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
import json, statistics as st
root=Path(__file__).resolve().parents[2]
out=root/'private/organization/s39-tests'
bands=out/'camera-band/261226-163119'
def read(f):return json.loads(f.read_text(encoding='utf8'))
stats=read(bands/'results.json')
hw=read(bands/'report.json')
assert not stats['host_only'] and stats['summary']['matched_bytes']==995328
assert hw['done']==1 and hw['fail']==hw['guard']==hw['owner']==0
assert hw['attempts']==hw['callbacks']==hw['returned']==13
names=['Gold 200','Portra 400','Ektar 100','UltraMax 400','Ektachrome E100',
       'C200','Superia X-TRA 400','Velvia 50','CineStill 800T','Tri-X 400','Velvia 50 · 1','Velvia 50 · 2']
labels=dict(dec='解码',lut='调色',enc='编码',rawms='CR2',other='校验及其他')
def shot(n):
    folder=(out/f'shot{n}.log').read_text(encoding='utf-8-sig').splitlines()[0].split('\\')[-1]
    d=read(root/'private/studio-link/samples'/folder/'task.json')['task']
    assert d['photo']==f'IMG_{n}.JPG' and d['raw']==1 and d['state']==3 and d['code']=='E00' and d['film']==8
    pair=(out/f'pair{n}.log').read_text(encoding='utf-8-sig')
    assert 'CR2 main preview matches' in pair
    assert n%2==0 or 'Decoded sensor array is identical' in pair
    d['other']=d['total']-sum(d[k] for k in labels if k!='other')
    return d
rows=[shot(n) for n in (3245,3246,3247,3248)]
def mean(a):return {k:st.mean(d[k] for d in a) for k in [*labels,'total']}
a,b=mean(rows[:2]),mean(rows[2:])
delta=100*(a['total']-b['total'])/a['total']
def table(headers,data):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+k+'</th>' for k in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{k}</td>' for k in row)+'</tr>' for row in data)+'</tbody></table></div>'
def secs(v):return str((Decimal(str(v))/1000).quantize(Decimal('.001'),rounding=ROUND_HALF_UP))
def cells(m):
    return [secs(m[k]) for k in [*labels,'total']]
shottable=table(['样本','版本','采样',*labels.values(),'总计'],[
    [x['photo'][4:8],'S38.1' if i<2 else 'S39','开' if i%2==0 else '关',*cells(x)] for i,x in enumerate(rows)]+[
    ['平均','S38.1','',*cells(a)],['平均','S39','',*cells(b)]])
bands_table=[]
for i,j in enumerate(stats['jobs']):
    v=j['band']
    bands_table.append([names[i],f"{hw['us'][i+1]/1000:.3f}",f"{v['scan']:,}",f"{v['q95_scan']:,}",
        f"{v['ratio_to_q95']:.2f} ×",f"{v['hw_vs_input']['all']['psnr_db']:.2f}",f"{v['q95_vs_input']['all']['psnr_db']:.2f}"])
bandtable=table(['配方','编码 ms','硬件 B','Q95 B','比值','硬件 dB','Q95 dB'],bands_table)
print('old',a,'new',b,'saving %',round(delta,3))

def makeplot():
    colors=['#5279b5','#169c92','#a26dc2','#dc9a3d','#a7b5ba']
    chart='<div class="key">'+''.join(f'<span><i style="background:{c}"></i>{label}</span>' for c,label in zip(colors,labels.values()))+'</div>'
    for n,row in enumerate(rows,3245):
        total=row['total']
        pieces=''.join(f'<div title="{labels[k]} {secs(row[k])} 秒" style="background:{color};width:{100*row[k]/52000:.4f}%"></div>' for k,color in zip(labels,colors))
        chart+=f'<div class="bar"><strong>{n}</strong><div class="track">{pieces}</div><b>{secs(total)}</b></div>'
    return chart
end=read(out/'end.json')
assert end['build']=='S39' and end['file']==3248 and not any(end[k] for k in ('busy','queued','error','received'))
assert all(j['match'] for j in stats['jobs']) and len({stats['jobs'][i]['band']['jpeg_sha256'] for i in (7,10,11)})==1
vol=lambda k:sum(j['band'][k] for j in stats['jobs'][:10])
dec=stats['decode_vs_ijg']
checklinks=''.join(f'<a href="pair{n}.log">{n} 核验 ↗</a>' for n in range(3245,3249))
io=table(['编号','源 JPEG 字节','进阶 JPEG 字节','读 s','写 s','单次最长 ms'],[[n,f"{d['rd']:,}",f"{d['wr']:,}",*[f"{d['tus'][k]/1e6:.3f}" for k in ('read_us','write_us')],f"{d['maxus']['jpeg_io_us']/1000:.2f}"] for n,d in enumerate(rows,3245)])
whole=read(out/'encode/continuous.json')
assert whole['complete_runs']==22 and whole['hardware_full_frame'] is False
assert len(whole['generated_frames'])==11 and all(r['identical_56_vs_8'] for r in whole['generated_frames'])
assert sum(bool(r.get('sensor_file_scan_equal')) for r in whole['generated_frames'])==2
assert read(out/'decode/sample3247/report.json')['summary']['pixels_exact']
page=f'''<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>S39 · 700D 实机结果</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f5f4;color:#152b31;font:16px/1.72 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}}
main{{width:min(1020px,94%);margin:36px auto 64px}}section,header{{padding:clamp(18px,4vw,42px);border-radius:18px;margin:16px 0;background:white}}header{{background:#122e36;color:white}}
small{{font:bold 13px/1.5 Consolas,monospace;letter-spacing:.12em;color:#57d4c6}}h1,h2,h3,p{{margin:0 0 14px}}h1{{font-size:clamp(25px,5vw,41px);line-height:1.25;margin-top:13px}}h2{{font-size:23px}}h3{{font-size:17px;margin-top:25px}}p:last-child{{margin-bottom:0}}
.cards{{display:flex;flex-wrap:wrap;gap:22px 56px;margin-top:24px;border-top:1px solid #45616b;padding-top:20px}}.cards span{{font-size:14px;color:#c5e0e5}}.cards b{{display:block;color:white;font-size:25px}}.cards span:last-child b{{color:#ffd098}}
.scroll{{overflow:auto}}table{{border-collapse:collapse;font-size:14px;text-align:right;width:100%;white-space:nowrap}}td,th{{padding:9px 10px;border-bottom:1px solid #dfe8e9}}th{{background:#ecf3f3}}td:first-child,th:first-child{{text-align:left}}
tbody tr:hover{{background:#f7f5e8}}.muted{{color:#455f65;font-size:14px;margin-top:15px}}.key,.bar,.track{{display:flex;align-items:center}}.key{{gap:6px 20px;flex-wrap:wrap;font-size:13px;margin-block:23px 14px}}.key i{{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}}.bar{{gap:13px;margin:10px 0;font-size:14px}}.track{{height:19px;flex:1;background:#f1f5f5;overflow:hidden;border-radius:4px}}.track div{{height:100%}}.bar:last-child{{margin-bottom:16px}}a{{color:#08746c;margin-right:14px}}.links{{line-height:2.1;display:flex;flex-wrap:wrap}}.note{{margin-top:18px;padding:17px;border-left:4px solid #dc9a3d;background:#fff9ec}}details{{margin-top:21px}}summary{{cursor:pointer;font-weight:600}}
</style><main>
<header><small>STUDIO S39　/　EOS 700D 1.1.5　/　2026.12.26</small>
<h1>十款胶片跑通硬件图带，日常整图仍需提速</h1>
<p>机身已装 S39。日常拍摄使用更新后的软件 JPEG 与调色内核，保留基础照片备份、进阶 JPEG 和 CR2 主预览。硬件试验只在内存中完成。</p>
<div class="cards"><span>机内调色逐字节核对<b>10 / 10 款</b></span><span>已归还的硬件请求<b>13 / 13 次</b></span><span>S39 两张日常显影均值<b>{secs(b['total'])} 秒</b></span><span>较旧样本多用时间<b>+{-delta:.1f}%</b></span></div></header>
<section><h2>01　从显影开始到机内任务完成</h2>
<p>18 mm、Av、f/3.5、Velvia 50、RAW + JPEG。各版第 1 张开启诊断采样，第 2 张关闭。单位为秒，包含校验和 CR2 更新，未计入照片传回电脑的时间。</p>
{makeplot()}{shottable}
<p class="note">这四张没有显示整机提速。自动曝光从 ISO 400、1/40 秒变为 ISO 500、1/30 秒。平均调色多用 1.850 秒，3248 的 JPEG 读写还出现了额外等待。两组各两张，无法由此分离版本、画面和卡速的影响。</p>
<details><summary>展开每张 JPEG 的读写明细</summary>{io}<p class="muted">读写耗时已经计入显影各阶段，不能再相加。四张均无队列重试，也没有回放或快门造成的等待。</p></details>
<h3>相同输入的两次独立对照</h3>
<p>以机身备份为输入，分别对旧版和新版 ARM 内核执行整张处理。3245 从 38.62 亿个指令位置降到 38.41 亿，减少 0.55%。3247 从 40.78 亿降到 40.44 亿，减少 0.83%。同一张的两版结果都逐字节匹配实机 JPEG。这些是离线计算量，不能当作机身秒数。</p>
<p class="muted">四张均验证尺寸为 5184 × 3456，CR2 主预览和对应的进阶 JPEG 相符。3245 与 3247 另有原始 CR2 对照，传感器数据流及解码采样完全一致。3246 与 3248 没有做原始采样前后比对。</p></section>
<section><h2>02　DIGIC 5 实机图带</h2>
<p>输入为 3245 基础照片顶部 5184 × 56 像素。硬件解码提交到回调 {hw['us'][0]/1000:.3f} ms。每款滤镜按整图尺寸初始化，43 行前瞻后得到首批 8 行。十款及两次额外对照的 995,328 字节 UYVY 均与独立调色结果一致。</p>
<p>12 次编码从提交到回调平均 {st.mean(hw['us'][1:])/1000:.3f} ms。这里不含安全间隔、消息回收、整图分带、读写和校验。试验中每次请求使用独立缓冲，尚未证明重复使用同一缓冲可安全处理全部 62 带。</p>
{bandtable}
<p class="muted">字节数只算压缩扫描数据。dB 为分别对编码前原生分量计算的 PSNR。最后两行用同一份 Velvia 像素尝试另两档参数。三次 JPEG 逐字节相同。</p>
<p class="note">12 份 JPEG 量化表全部为 1。前十款的硬件码量合计为 Q95 的 {vol('scan')/vol('q95_scan'):.2f} 倍。画质指标较高，但会增加 JPEG 和 CR2 预览写入及回读量。当前保留日常软件 Q95。</p>
<h3>硬件解码与参考软件的差异</h3>
<p>亮度平均绝对误差 {dec['y']['mae']:.3f} 级，最大 {dec['y']['max']} 级，PSNR {dec['y']['psnr_db']:.2f} dB。Cb、Cr 最大误差分别 {dec['cb']['max']}、{dec['cr']['max']} 级。调色核对使用实机解码结果作为共同输入。</p></section>
<section><h2>03　整幅连续调色的离线验证</h2>
<p>电脑端用 3245 的十个配方和 3247 的 Velvia 50 做了 22 次整图对照。以 56 行和 8 行两种方式连续送入，保留 43 行前瞻，并在末尾一次排空。每组完整打包样本及软件 Q95 文件逐字节一致。两张 Velvia 50 的压缩主扫描也与实机对应成片一致。</p>
<p>3247 的 62 个分带里，7 个超过 128 KiB，最大 139,303 字节。分带后还原的 35,831,808 个分量及原始熵均完全一致。这项验证不包含实机硬件反复复用同一页。</p>
<div class="links"><a href="encode/continuous.json">22 次对照 ↗</a><a href="decode/sample3247/report.json">分带还原 ↗</a></div></section>
<section><h2>04　验收及可追溯记录</h2>
<p>两次独立构建的 87 个文件一致。115 项电脑测试通过。13 项整机仿真中，首次回放检查未捕捉到半按，原版二进制完整复测通过。实机安装后核对 37 项，暂存已清空。试验后重启，小堆恢复到 24,520 字节。末次拍摄后队列为空。</p>
<div class="links">{checklinks}<a href="camera-band/{bands.name}/report.json">机内回执 ↗</a><a href="camera-band/{bands.name}/results.json">逐项像素核验 ↗</a><a href="frame3247.log">同源复算 ↗</a><a href="photo-play-repeat.log">回放复测 ↗</a><a href="end.json">最终状态 ↗</a></div></section>
</main></html>'''
(out/'field.html').write_text(page,encoding='utf8')

# Public view has only aggregated results. Do not include input pictures, paths or local log links.
import re
public=re.sub(r'<div class="links">.*?</div>', '',page)
assert 'private/' not in public and 'file://' not in public
(root/'docs/s39-report.html').write_bytes(public.encode('utf8'))
