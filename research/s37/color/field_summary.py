#!/usr/bin/env python3
"""Regenerate the same-algorithm results page from completed ARM runs."""
import json
from pathlib import Path
from hashlib import sha256
from field_replay import HASHES,HERE,SAMPLES,SHOTS,ROOT
def main():
    if not __debug__:raise RuntimeError('Assertions required')
    rows=[]
    for n,(case,build,known) in SHOTS.items():
        log=HERE/f'replay-{n}.json'
        if not log.exists():continue
        r=json.loads(log.read_text())
        assert r['version']==build and r['photo']==f'IMG_{n}.JPG'
        assert r['complete_jpeg_identical'] and r['metadata_preserved'] and r['film']==8
        assert r['module_sha256']==HASHES['JSTREAM.MO'] and r['lut_sha256']==HASHES['08.BIN']
        src=(SAMPLES/r['sample']/'source.JPG').read_bytes()
        jpg=(ROOT/f'private/organization/{case}-tests/post{n}'/r['photo']).read_bytes()
        assert sha256(src).hexdigest()==r['source_sha256'] and len(src)==r['source_size']
        assert sha256(jpg).hexdigest()==r['arm_sha256']==r['camera_sha256']
        assert len(jpg)==r['camera_size']==r['arm_size'] and src!=jpg
        rows.append((n,r))
    text=['# S37 与 S37.1 实拍 JPEG 整图对照','',
          f'已完成 {len(rows)} 组独立的 ARM 软件回放。合计 {sum(r["arm_size"] for _,r in rows):,} 字节，全部与相机生成的进阶 JPEG 逐字节相同。每组都从对应的原始基础 JPEG 开始处理，胶片为 8 号 Velvia 50。','',
          '| 实机与日志 | 版本 | 基础 JPEG 字节 | 成片字节 | 缩略图字节 | JPEG 区 / LUT 段 | 完整结果 |',
          '|---|---|---:|---:|---:|---:|---|']
    for n,r in rows:
        text.append(f'| [{n}](replay-{n}.json) | {r["version"]} | {r["source_size"]:,} | {r["arm_size"]:,} | {r["thumbnail_bytes"]:,} | {r["jpeg_layout"]} / {r["lut_parts"]} | 全字节一致 |')
    text+=['','## 检查范围','',
           '对照直接使用 S36 发布的 JSTREAM.MO 和 08.BIN。先核对其与每个被测版本发布文件的 SHA-256，再把原始模块链接为临时 ELF。Unicorn 执行该模块的 ARM 解码、胶片计算、缩略图更新与重新编码。脚本只把基础 JPEG 传入模块。实机进阶 JPEG 用于终点比较，先校验导出凭证，再检查输出字节、缩略图替换及 EXIF、MakerNote、XMP 保留。测试采用记录的 JPEG 区数和 LUT 分段数，分段模式的仿真地址与原机分配无关。输出 JPEG 仅留在内存中。','',
           '结果证明这些实拍样本上的机内软件显影与既有发布算法一致。没有测量 DIGIC 硬件编码器的输出或速度，也没有用实验性调色原型替换成片。','',
           '## 复跑','',
           '需本机私有原图、机身导出的成片、对应发布包和 WSL 工具链。按末尾编号选择样本。','',
           '~~~sh','source ~/ml700d-work/env.sh',
           'python3 -B research/s37/color/field_replay.py '+' '.join(str(n) for n,_ in rows),
           'python3 -B research/s37/color/field_summary.py','~~~','']
    (HERE/'field.md').write_text('\n'.join(text),encoding='utf8')
    print(text[2])
if __name__=='__main__':main()
