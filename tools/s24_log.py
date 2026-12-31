#!/usr/bin/env python3
"""Read-only Studio S24 timing and event reader. Pass a file or the ML/FILM folder."""
import argparse
from pathlib import Path
import json
import re
import sys

KINDS = ("?", "state", "input", "request", "confirmed", "film", "capture",
         "queued", "begin", "pause", "release", "end", "memory", "stop",
         "retry", "skipped", "card")
FIELDS = {
    "crpart": ("prepare_ms", "copy_ms", "verify_ms", "commit_ms"),
    "stalls": ("shutter_ms", "device_ms", "lv_ms", "play_ms", "dialog_ms"),
    "maxus": ("jpeg_io_us", "cr2_io_us"),
    "latency": ("wheel_samples","wheel_p95_ms","half_samples","half_p95_ms"),
    "lcd": ("transitions", "flips", "drops", "repairs", "reuses"),
    "ram": ("current", "peak", "photo", "photo_peak", "blocks", "denied"),
    "tus": ("read_us", "write_us"),
    "wake": ("watcher", "worker"),
}
def parse(line):
    version, name, film, status, *values = line.split()
    if version != "S24" or not re.fullmatch(r'E[0-9]{2}',status) or not film.startswith("film="):
        raise ValueError("invalid header")
    row = {"photo": name, "film": int(film[5:]), "code": status}
    for item in values:
        key, raw = item.split("=", 1)
        if key in row:
            raise ValueError(f"duplicate {key}")
        if key == "trace":
            events=[]
            for evt in raw.split(","):
                if not evt:
                    continue
                time, kind, a, b = (int(x,16) for x in evt.split("."))
                if kind<0 or kind>=len(KINDS) or len(events)>=16:
                    raise ValueError("invalid event")
                events.append(dict(clock_ms=time, event=KINDS[kind], a=a, b=b))
            row[key]=events
        elif key in ("job", "recipe"):
            if not re.fullmatch(r"0x[0-9a-fA-F]{1,8}",raw):
                raise ValueError(f"invalid {key}")
            row[key] = int(raw,16)
        elif key in FIELDS:
            nums = [int(x) for x in raw.split("/")]
            if len(nums)!=len(FIELDS[key]):
                raise ValueError(f"unexpected {key}")
            row[key] = dict(zip(FIELDS[key],nums))
        else:
            row[key] = int(raw)
    needed={'total','queue','wait','state','paired','raw','trace','resume','pending','trim','skipped','lost','unsaved','ticket','job','recipe','outcome','review'} | set(FIELDS)
    if not needed.issubset(row):
        raise ValueError("incomplete record")
    row["active_ms"]=row["total"]-row["wait"]
    row["elapsed_ms"]=row["total"]+row["queue"]
    return row

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--trace",action="store_true")
    args=parser.parse_args()
    paths = [args.path]
    if args.path.is_dir():
        paths=sorted(p for p in args.path.iterdir() if re.fullmatch(r"S24[A-G]?\.LOG",p.name,re.I) and p.is_file())
    rows=[]
    errors=0
    for file in paths:
        with file.open('rb') as fp:
            for i,raw in enumerate(fp,1):
                try:
                    if len(raw)>1664 or not raw.endswith(b'\n'):
                        raise ValueError("invalid length or torn tail")
                    rows.append(parse(raw.decode('ascii')))
                except ValueError as exc:
                    errors+=1
                    print(f"{file.name} line {i}: {exc}",file=sys.stderr)
    if args.json:
        print(json.dumps(rows,indent=2))
    else:
        for r in rows:
            cr=r["crpart"]
            result = {0:"untracked",1:"complete",2:"retry",3:"review"}.get(r["outcome"],"unknown")
            lat=r["latency"]
            def bound(kind):
                n=lat[kind+"_samples"]
                val=lat[kind+"_p95_ms"]
                return "--" if n==0 else (">1000" if val==1001 else "<="+str(val))+f"ms({n})"
            print(f"{r['photo']}  {r['code']}  paired={r['paired']} raw={r['raw']} resume={r['resume']}  "
                  f"V{r['ticket']} #{r['job']} LUT={r['recipe']:08X} {result} review={r['review']}  "
                  f"queue {r['queue']/1000:.2f}s  active {r['active_ms']/1000:.2f}s  paused {r['wait']/1000:.2f}s  "
                  f"CR2 copy/check {cr['copy_ms']}/{cr['verify_ms']}ms  "
                  f"P95 wheel {bound('wheel')} half {bound('half')}  "
                  f"skipped={r['skipped']} unsaved={r['unsaved']} lost={r['lost']} trim={r['trim']}")
            if args.trace:
                for e in r["trace"]:
                    print(f"  {e['clock_ms']:>10} ms   {e['event']:<11} {e['a']:>8} {e['b']:>8}")
    return int(errors>0 or not rows)

if __name__=="__main__":
    sys.exit(main())
