#!/usr/bin/env python3
"""Inspect Studio S21–S28 pending files in a card root or local snapshot. Never writes."""
import hashlib
import argparse
from pathlib import Path
import re
import struct
import sys

RECORDS = {80: struct.Struct("<9I32s3I"), 100: struct.Struct("<9I32s8I")}
NAME = re.compile(rb"[AB]:/DCIM/([1-9][0-9]{2}[A-Z0-9_]{5})/([A-Z0-9_]{4}[0-9]{4}\.JPG)\0{3}")

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def fnv(data):
    h = 2166136261
    for b in data:
        h = ((h ^ b)*16777619) & 0xffffffff
    return h

def read_ticket(path):
    with path.open("rb") as fp:
        data = fp.read(101)
    size = len(data)
    check(size in RECORDS, "记录长度错误")
    r = RECORDS[size].unpack(data)
    magic, version, slot, stock, mode, n, head, raw_n, raw_head, name, done, digest = r[:12]
    check(magic == 0x31514c53 and version == (1 if size==80 else 2) and fnv(data[:-4])==r[-1],
          "格式或校验不匹配")
    check(1 <= slot <= 64 and path.stem.upper()==f"Q{slot:07d}", "槽号不匹配")
    check(1 <= stock <= 10 and mode in (0,1,2) and 1024 <= n <= 40<<20 and head, "配方或原件描述不完整")
    check(4096 <= raw_n <= 64<<20 and raw_head if mode==1 else
          not raw_n and not raw_head and (version==1 or not r[16]), "RAW 描述不匹配")
    check(1024 <= done <= 40<<20 if path.suffix.upper()==".JOK" else not done and not digest,
          "进阶 JPEG 描述不匹配")
    parts = NAME.fullmatch(name)
    check(parts and parts[2][-8:-4] != b"0000", "无效照片路径")
    check(version == 1 or r[12], "缺少任务序号")
    return r, Path(*(s.decode("ascii") for s in parts.groups()))

def original(path, n, h, sample, span):
    if path.stat().st_size != n:
        return False
    with path.open("rb") as fp:
        def at(pos, count):
            fp.seek(pos)
            buf=fp.read(count)
            check(len(buf)==count, "原件短读")
            return buf
        if fnv(at(0,span)) != h:
            return False
        return sample is None or fnv(at((n//2)&~511,512)+at(n-512,512))==sample

# Keep exact binary identities independent of the recovery policy. FNV values
# are identifiers, not ordered releases. Unknown modules fail closed.
LEGACY, S25, S26, S27, S28 = 1792521986, 167409924, 2045166842, 3415231599, 1023491073
CODECS = {
    LEGACY: "110182d725b0a9dfd9db0faf5d4b6d9c964a32f718141d78d27e7533095c8567",
    S25: "225ee369f17e1be0412af28fec1a8502f55235f2044b93f06929b03fe423b34c",
    S28: "fc6fb56cb5b04dfec70fb697bbd0fee0664db7e5de8ed6ed7c4af98a86abba7c",
    S27: "528d1fe5545a992328882518828b483311856b5a5bcd23fba270632cca8562a0",
    S26: "b1fd4f081baf715e45459a75a2eedd3708cbc7d3b1ad5ed6e1e323b54b8b6bc9",
}
# Only these upgrades are accepted by the corresponding camera workers.
UPGRADES = {S28: ("S28", (LEGACY, S25, S26, S27)), S27: ("S27", (LEGACY, S25, S26)), S25: ("S25", (LEGACY,)), S26: ("S26", (LEGACY, S25))}
RECIPES = (0,344858026,4005983719,111439903,81606413,1320897217,
           3352337772,2605092968,2716427182,3168817225,1033100641)

def assets(film, r):
    codec = film/"JSTREAM.MO"
    check(0 < codec.stat().st_size <= 1<<20, "JSTREAM.MO 大小异常")
    data = codec.read_bytes()
    engine = fnv(data)
    check(CODECS.get(engine) == hashlib.sha256(data).hexdigest(), "JSTREAM.MO 版本未经核验")
    ticket = LEGACY if r[1] == 1 else r[14]
    version = ""
    if ticket != engine:
        version, supported = UPGRADES.get(engine, ("", ()))
        check(ticket in supported, "JSTREAM.MO 与任务不符")
    lut = film/f"{r[3]:02d}.BIN"
    check(lut.stat().st_size == 215686 and fnv(lut.read_bytes()) == RECIPES[r[3]]
          and (r[1] == 1 or r[13] == RECIPES[r[3]]), lut.name+" 与任务不符")
    return version

def describe(root, files):
    check(".PND" in files, "只有 JOK，缺少 PND")
    r, name = read_ticket(files[".PND"])
    v2 = r[1] == 2
    print(f"  {name.as_posix()} F{r[3]:02d} V{r[1]}" + (f" #{r[12]}" if v2 else ""))
    film=root/"ML/FILM"
    upgrade=assets(film, r)
    jpg=root/"DCIM"/name
    base=film/"BACKUP"/name
    receipt=None
    if ".JOK" in files:
        receipt,_=read_ticket(files[".JOK"])
        check(r[:10]==receipt[:10] and r[12:-1]==receipt[12:-1], "PND 和 JOK 不属于同一任务")
    check(jpg.is_file(), "DCIM 缺少 JPEG，检查有无删片或改名中断")
    if base.is_file():
        check(receipt and original(base,r[5],r[6],r[15] if v2 else None,1024), "缺少回执或基础备份不匹配")
        check(jpg.stat().st_size==receipt[10] and fnv(jpg.read_bytes())==receipt[11], "进阶 JPEG 与回执不符")
        status="进阶 JPEG 与回执一致"
    else:
        check(original(jpg,r[5],r[6],r[15] if v2 else None,1024), "DCIM 基础 JPEG 抽样不匹配")
        status="基础 JPEG 抽样相符" + ("，已有回执" if receipt else "")
    if r[4]==1:
        cr2=jpg.with_suffix(".CR2")
        source=base.with_suffix(".CR2")
        check(cr2.is_file(), "DCIM 缺少 CR2")
        backup=source.is_file()
        check(not backup or base.is_file(), "CR2 备份与 JPEG 状态不一致")
        check(original(source if backup else cr2,r[7],r[8],r[16] if v2 else None,4096), "原 CR2 抽样不匹配")
        status+="，"+("CR2 备份抽样相符，主预览需另验" if backup else "原 CR2 抽样相符")
    if upgrade:
        print(f"  {upgrade} 可接续旧版记录，须配套 {upgrade} 启动文件")
    print(" ",status)

def inspect(root):
    slots={}
    for p in sorted((root/"ML/FILM").iterdir()):
        ext=p.suffix.upper()
        if ext not in (".PND",".JOK"):
            continue
        group=slots.setdefault(p.stem.upper(),{})
        check(ext not in group, "存在大小写冲突的任务文件")
        group[ext]=p
    errors=0
    for slot, files in slots.items():
        print(slot)
        try:
            describe(root, files)
        except (OSError, ValueError) as exc:
            print("  待查", exc)
            errors+=1
    print(f"记录槽 {len(slots)}，异常 {errors}。仅检查现存记录，不代表全部照片均已显影。")
    return int(errors>0)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path,help="卡根目录，或保留 ML/FILM 和 DCIM 的完整副本")
    try:
        sys.exit(inspect(parser.parse_args().root))
    except (OSError,ValueError) as exc:
        sys.exit(str(exc))
