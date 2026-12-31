"""Local, image-free timing and pixel report. No camera operations."""
import json,statistics as st
from pathlib import Path
from hashlib import sha256
root=Path(__file__).resolve().parents[3]
local=root/'private/organization'
out=local/'s37-tests'
def read(p):return json.loads(p.read_text('utf-8-sig'))
def tag(n):return 'S36' if n<=3232 else 'S36.1' if n<=3236 else 'S37' if n<=3240 else 'S37.1'
rows=[]
probes=[]
for f in sorted((root/'private/studio-link/samples').glob('*/task.json')):
    j=read(f)['task']
    num=int(j['photo'][4:8])
    if not 3230<=num<=3248:continue
    version=read(f.with_name('before.json'))['build']
    if version!=tag(num):continue
    d=local/(version.lower().replace('.1','a')+'-tests')
    if not (d/'results.json').exists():continue
    r=next((x for x in read(d/'results.json') if x['source']==f.parent.name),None)
    if not r:continue
    assert j['paired']==j['raw']==1 and j['pct']==100 and j['code']=='E00' and j['film']==8
    probe=f.with_name('edges.json').exists()
    row=dict(n=num,v=version,probe=probe,exposure=round(1/r['exposure'][0]),focal=r['exposure'][3],
             pages=j['cr30']['last_pages'],align=j.get('cr37',{}).get('aligned_writes'),
             writes=j.get('cr37',{}).get('build_writes'),copy=j['crpart']['copy_ms'],verify=j['crpart']['verify_ms'],
             extra=j['total']-sum(j[k] for k in ['dec','lut','enc','rawms']),
             **{k:j[k] for k in ['total','dec','enc','lut','rawms']})
    if probe and num>=3237:
        e=read(d/'encode'/f'{num}.json')
        x=read(d/'decode'/f'{num}-phase.json')
        assert e['file']==x['file']==num and not e['autonomous_encode_proven']
        replay=read(root/'research/s37/color'/f'replay-{num}.json')
        assert replay['complete_jpeg_identical'] and replay['metadata_preserved']
        assert replay['source_sha256']==sha256(f.with_name('source.JPG').read_bytes()).hexdigest()
        assert replay['camera_sha256']==replay['arm_sha256']==read(f.with_name('jpeg.json'))['sha256']
        probes.append(dict(n=num,arm_size=replay['arm_size'],whole=e['all_five_lengths_match'],main=e['external']['overall'],
                     small=e['embedded']['overall'],exact=x['exact'],close=x['within1'],mae=x['mae']['all'],
                     verdict=x['verdict'],raw='Decoded sensor array is identical' in (d/f'pair{num}.log').read_text('utf-8-sig')))
    rows.append(row)
assert rows and len({r['n'] for r in rows})==len(rows)
groups=[('S36 系列',[r for r in rows if r['n']<3237])]+[(v,[r for r in rows if r['v']==v]) for v in ('S37','S37.1')]
groups=[g for g in groups if g[1]]
def metrics(rs):
    return dict(count=len(rs),**{k:round(st.mean(r[k] for r in rs)/1000,4) for k in ('total','rawms','copy','verify','dec','lut','enc')},
                median=st.median(r['total'] for r in rs)/1000,raw_median=st.median(r['rawms'] for r in rs)/1000)
info={name:metrics(g) for name,g in groups}
for n,m in info.items():print(n,m)
(out/'comparison.json').write_text(json.dumps(dict(metrics=info,rows=rows,probes=probes),indent=2,ensure_ascii=False),encoding='utf8')
def table(head,body):
    return '<div class="scroll"><table><tr>'+''.join('<th>'+k+'</th>' for k in head.split())+'</tr>'+''.join('<tr>'+''.join('<td>'+str(v)+'</td>' for v in a)+'</tr>' for a in body)+'</table></div>'
html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>700D · 显影实测</title>
<style>*{box-sizing:border-box}body{margin:0 auto;padding:42px 5vw 80px;max-width:1250px;background:#131718;color:#f6f4ec;font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}a,small{color:#f4bd66}h1{font-size:clamp(30px,5vw,58px);letter-spacing:-.04em;line-height:1.14}h2{margin:45px 0 15px;font-size:23px}p{color:#b7c1bf;max-width:78ch}table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px}td,th{border-bottom:1px solid #343a39;text-align:right;padding:10px 7px}td:first-child,th:first-child{text-align:left}th{color:#93a19e;font-size:13px}.scroll{overflow-x:auto}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:24px}article{border-top:2px solid #cd9b51;padding-top:13px}strong{display:block;font-size:34px}.bar{display:flex;height:14px;margin:14px 0 9px;border-radius:3px;overflow:hidden;background:#282f2e}.key{display:flex;gap:18px;flex-wrap:wrap;font-size:13px}button{cursor:pointer;color:#ecdfca;border:1px solid #535c57;background:transparent;padding:7px 12px;border-radius:5px}button[aria-pressed=true]{background:#efbd76;color:#151511}footer{margin-top:42px}small{letter-spacing:.1em}</style>
<small>EOS 700D　 /　 DIGIC 5　 /　 VELVIA 50</small><h1>每张照片的显影时间</h1>
<p>18 mm · Av · f/5.6 · ISO 6400。按实拍编号汇总，保留慢张。柱长使用同一时间刻度。开启专项采样时只观测佳能处理照片，机内胶片显影使用软件 JPEG。</p><section>'''
keys=['dec','lut','enc','rawms','extra']
colors=['#77b0c3','#ecc17b','#d8825f','#85c6a2','#858c89']
def bar(r):
    return '<div class="bar">'+''.join(f'<i title="{r[k]/1000:.3f} 秒" style="width:{r[k]/600:.4f}%;background:{c}"></i>' for k,c in zip(keys,colors))+'</div>'
for title,g in groups:
    m=info[title]
    html+=f'<article>{title}　·　{len(g)} 张<strong>{m["total"]:.3f} 秒</strong>平均总耗时'+bar({k:st.mean(r[k] for r in g) for k in keys})+f'中位 {m["median"]:.3f} 秒<br>CR2 平均 {m["rawms"]:.3f} 秒</article>'
html+='</section><p class="key">'+''.join(f'<span style="color:{c}">● {k}</span>' for c,k in zip(colors,['JPEG 解码','调色','JPEG 编码','CR2','其余']))+'</p>'
html+='<h2>逐张记录</h2><div id="filter"><button aria-pressed="true">全部</button> <button>普通</button> <button>专项</button></div><div id="detail">'
html+=table('编号 版本 模式 快门 总秒数 解码 调色 编码 CR2 生成 复核 页数 对齐写/构建写',[[r['n'],r['v'],'专项' if r['probe'] else '普通','1/'+str(r['exposure']),*[f"{r[k]/1000:.3f}" for k in ('total','dec','lut','enc','rawms','copy','verify')],r['pages'],f"{r['align']}/{r['writes']}" if r['writes'] else '—'] for r in rows])
html+='''</div><p>筛选只改变逐张记录。生成、复核均计入 CR2。总时长取机身日志，不含电脑读回。不同曝光、文件内容、卡速和可用内存会影响时间，少量样本不能证明稳定提速。</p>
<h2>同一张照片的像素核验</h2>'''
html+=table('编号 外置系数精确/4096 内嵌系数精确/4096 最大系数差 解码精确/2048 解码差≤1 解码平均绝对差 RAW逐字节',[[p['n'],p['main']['exact'],p['small']['exact'],max(p['main']['max_quant_delta'],p['small']['max_quant_delta']),p['exact'],p['close'],p['mae'],'通过' if p['raw'] else '待核'] for p in probes])
total=sum(p['arm_size'] for p in probes)
html+=f'<p>对 {len(probes)} 张专项照片，用同一发布版 ARM 软件从原始 JPEG 重新显影，{total:,} 字节全部一致。<a href="../../../research/s37/color/field.md">完整文件对照</a></p>'
html+='''<p>每张上、下半幅合计取 16 个编码输入块，在解码输出取 8 块。使用 3237 选定缩放模型，3239 起保持模型不变。采样一致只说明这些位置和原厂文件相符，未验证自主提交和异常停机。</p>
<footer><a href="../../../docs/studio-s37.md">开发说明</a>　<a href="../../../research/s37/README.md">算法与实验</a>　<a href="../../../index.html">工程首页</a></footer>
<script>const b=[...document.querySelectorAll('button')];b.forEach((btn,i)=>btn.onclick=()=>{b.forEach(x=>x.setAttribute('aria-pressed',x===btn));document.querySelectorAll('#detail tr:not(:first-child)').forEach(tr=>tr.hidden=!!i&&tr.cells[2].textContent!==btn.textContent)})</script></html>'''
(out/'field.html').write_text(html,encoding='utf8')
