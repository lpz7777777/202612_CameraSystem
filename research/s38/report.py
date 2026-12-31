"""Generate a local report for the specific December 26 lab session. Only the synthetic chart is embedded."""
from pathlib import Path
from hashlib import sha256
from base64 import b64encode
import json
from PIL import Image
root=Path(__file__).resolve().parents[2]
prior=root/'private/organization/s38-tests'
out=root/'private/organization/s38a-tests'
p=out/'chart/261226-160445'
def load(path):return json.loads(path.read_text(encoding='utf8'))
def digest(b):return sha256(b).hexdigest()
def href(b):return 'data:image/jpeg;base64,'+b64encode(b).decode()
def files(r):
    d=root/Path(r['logs'].replace('\\','/'))
    return {k.relative_to(d).as_posix():digest(k.read_bytes()) for k in d.rglob('*') if k.is_file() and k.name!='manifest.json'}
assert __debug__
records=[load(d/('usb-20261226-'+name+'.json')) for d,name in [(prior,'155704-637504'),(out,'160437-392462'),(out,'160600-063097')]]
logs=files(records[0])
assert len(logs)==8 and all(files(rec)==logs and rec['matched']==37 and rec['inbox'] is None for rec in records)
s=records[-1]['after']
a,b=load(p/'before.json'),load(p/'after.json')
assert s['small']==a['small']==21448 and b['small']==21352
for row in (a,b,s):
    assert row['file']==3244 and row['build']=='S38.1' and row['lab']==3
    assert not any(row[k] for k in ['received','queued','io','error','busy'])
r=load(p/'report.json')
comp=load(p/'compare.json')
orig=bytes(int(i) for i in (root/'firmware/s38/chart.h').read_text().split('{')[1].split('}')[0].split(',') if i.strip())
jpg=(p/'output.jpg').read_bytes()
assert digest(orig)=='5dcd0539c513f1e5c194d9363b2843909b94f2166c40e186b5d8d3ed5278d956'
assert digest(jpg)==comp['sha256'] and digest(orig)!=digest(jpg) and len(jpg)==r['length']==1793
assert digest((p/'decoded.uyvy').read_bytes())==comp['source']['sha256']
assert all(max(t)==min(t)==1 for t in Image.open(p/'output.jpg').quantization.values())
assert (r['dec_us'],r['enc_us'],r['attempts'],r['callbacks'])==(2560,2301,2,2)
assert (r['phase'],r['guard'],r['fail'],r['before'],r['after'],r['owner'],r['released'])==(6,0,0,65536,65536,0,1)
for name in ('source','encoded','pipeline'):
    assert sum(comp[name][c]['exact'] for c in ['Y','Cb','Cr'])==38400
assert [comp['negative'][c]['mae'] for c in ['Y','Cb','Cr']]==[8,5,5]
assert [v['first_tick'] for v in load(p/'digic.json')['rows']]==[89,180]
assert load(prior/'bridge/summary.json')['entropy_bytes']==39949898
assert load(prior/'resize/quality.json')['groups']['large']['medians']['roundtrip_ms']==1589.157
rate=load(out/'rate/summary.json')
assert rate['q95']==39949898 and rate['observed_dqt']==94494574 and not rate['hardware_timing']
seal=dict(logs=logs,accepted=37,before=a['small'],post=b['small'],restart=s['small'],frame=s['file'],source=digest(orig),output=digest(jpg))
(out/'verified.json').write_text(json.dumps(seal,indent=2)+'\n')
html="""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Studio S38.1 · 700D 实机编解码</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101415;color:#eff2ed;font:16px/1.7 "Microsoft YaHei",sans-serif}
main{max-width:1060px;margin:auto;padding:38px 5vw 60px}header,footer{font:600 12px/1.5 Consolas,monospace;letter-spacing:1.6px;display:flex;justify-content:space-between;gap:16px;padding-bottom:18px;border-bottom:1px solid #47504e;color:#a4b5b1}
em{color:#f9bc62;font-style:normal}h1{font-size:clamp(28px,4vw,46px);letter-spacing:-1px;margin:32px 0 6px;line-height:1.3}h2{font-size:22px;margin:32px 0 12px}
p{color:#b7c5c2;margin:10px 0 18px}strong{color:#97daca}
.stats{display:grid;grid-template-columns:repeat(3,1fr);margin:25px 0;padding:20px 0;border-block:1px solid #47504e;gap:12px}
.stats span,small{display:block;font-size:13px;color:#adbfba}b{display:block;font:600 clamp(21px,4.4vw,39px)/1.3 Consolas,monospace;white-space:nowrap}
.plate{display:grid;grid-template-columns:1.2fr 1fr;gap:6%;align-items:center}.images{position:relative;aspect-ratio:4/3;overflow:hidden;touch-action:pan-y;--pos:50%;cursor:ew-resize}
img,.images i{position:absolute;inset:0;width:100%;height:100%;image-rendering:pixelated}.top{clip-path:inset(0 calc(100% - var(--pos)) 0 0)}.images i{left:var(--pos);border-left:2px solid white;width:2px;box-shadow:0 0 6px #182625}
input{width:100%;margin:12px 0;accent-color:#ffc16a}.lbl{display:flex;justify-content:space-between;font-size:13px;color:#e8ecea}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{text-align:right;border-bottom:1px solid #36413f;padding:10px 3px}th{color:#a8bab4;font-size:13px}th:first-child,td:first-child{text-align:left}footer{margin-top:32px;border-bottom:none;border-top:1px solid #47504e;padding-top:18px}
a{color:#97daca}code{font-size:13px;overflow-wrap:anywhere}details{color:#b7c5c2}summary{cursor:pointer}
@media(max-width:700px){.plate{display:block}.stats{grid-template-columns:1fr 1fr}.stats div:last-child{grid-column:span 2}td{font-size:14px}header{letter-spacing:.5px}}
</style>
<main>
<header><span><em>STUDIO</em> / EOS 700D</span><span>S38.1 &nbsp; 2026.12.26</span></header>
<h1>机内 JPEG 编解码实测通过</h1>
<p>魔灯用内置色块图调用佳能 ImagePlay，修改亮度和色度后重新编码。实验没有按快门，机身照片编号保持在 3244。<strong>日常胶片显影仍使用软件 JPEG。</strong></p>
<div class="stats"><div><span>解码提交至回调</span><b>2.560 <small style="display:inline">ms</small></b></div><div><span>编码提交至回调</span><b>2.301 <small style="display:inline">ms</small></b></div><div><span>调色后样本精确匹配</span><b><em>38,400</em> / 38,400</b></div></div>
<section class="plate"><div><div class="images" id="img"><img alt="机身编码输出" src="@output"><img class="top" alt="原始测试图" src="@input"><i></i></div>
<input aria-label="输入和机身输出分界" type="range" min="0" max="100" value="50" id="slider">
<div class="lbl"><span>左侧　原始输入</span><span>机身输出　右侧</span></div></div>
<div><h2>移动分界线比较实图</h2>
<p>两份 JPEG 都是 1,793 字节，文件内容不同。单独解码并读取 4:2:2 原始平面，可以确认变化出现在每一个样本。</p>
<table><tr><th>通道</th><th>设定变化</th><th>符合预期</th></tr><tr><td>亮度 Y</td><td>+8</td><td>19,200</td></tr><tr><td>蓝色差 Cb</td><td>−5</td><td>9,600</td></tr><tr><td>红色差 Cr</td><td>+5</td><td>9,600</td></tr></table>
<p>150 个色块各自颜色均匀。这个小图不含复杂纹理，不能代表照片的细节和噪声。</p></div></section>
<h2>原厂缩图对照</h2><p>使用同一张 5184 × 3456 测试照片，两个尺寸分别重复三次，同档文件逐字节一致。这里的时间包含 USB 请求，与上方的回调计时口径不同。</p>
<table><tr><th>尺寸</th><th>请求中位</th><th>含回读与释放</th><th>JPEG 字节</th></tr><tr><td>640 × 480</td><td>1.243 s</td><td>1.322 s</td><td>262,917</td></tr><tr><td>1632 × 1088</td><td>1.245 s</td><td>1.589 s</td><td>1,576,337</td></tr></table>
<h2>大图接入前的写卡成本</h2>
<p>六张真实照片分别从基础 JPEG 重新调色。给相同的 4:2:2 像素只更换量化表，在电脑上用同一个 IJG 10 编码器比较 JPEG 压缩数据的大小。下图统计六张的总量，不含元数据。</p>
<div class="lbl"><span>当前 Q95</span><span>39.95 MB</span></div>
<div style="height:12px;background:#97daca;width:42.277%;margin:6px 0 18px"></div>
<div class="lbl"><span>色块实测量化表</span><span>94.49 MB</span></div>
<div style="height:12px;background:#f9bc62;margin:6px 0 12px"></div>
<p>JPEG 主体增至 <em>2.37 倍</em>。这是编码设置的离线对照。机身全尺寸输出还要实测，不能套用缩图时间或假设 16 MiB 足够。</p>
<h2>实机证据与限制</h2>
<p>第 89 和 180 个采样点均记录到 R25、W18 及 JPEG 中断登记。实际两次消息通知均返回 0，五段保护区完好。原厂服务引用归零并恢复暂停。物理通道在异常退出时能否完全排空，仍需另行验证。</p>
<p>小堆可用字节从 21,448 到 21,352，重启后回到 21,448。37 项程序文件符合清单，8 份历史日志逐字节未变。160 × 120 的单次结果不用于估算整张照片的显影速度。</p>
<details><summary>原始证据和校验值</summary>
<p>输入 SHA-256<br><code>@insha</code><br>输出 SHA-256<br><code>@outsha</code></p>
<a href="chart/261226-160445/report.json">机身报告</a>　<a href="chart/261226-160445/compare.json">原始平面对照</a>　<a href="chart/261226-160445/edges.json">通道采样</a>　<a href="verified.json">日志校验</a></details>
<footer><span>700D · 1.1.5</span><span>160 × 120 / YUV 4:2:2</span></footer></main>
<script>
const s=document.getElementById('slider'),img=document.getElementById('img');
const show=()=>img.style.setProperty('--pos',s.value+'%');s.oninput=show;
function adjust(e){let r=img.getBoundingClientRect();s.value=100*(e.clientX-r.left)/r.width;show()}
img.onpointerdown=e=>{img.setPointerCapture(e.pointerId);adjust(e)};img.onpointermove=e=>{if(img.hasPointerCapture(e.pointerId))adjust(e)};
</script></html>"""
html=html.replace('@input',href(orig)).replace('@output',href(jpg)).replace('@insha',digest(orig)).replace('@outsha',digest(jpg))
(out/'field.html').write_text(html,encoding='utf8')
print('PASS chart, 37 items, eight unchanged logs, recovery. Report',out/'field.html')
