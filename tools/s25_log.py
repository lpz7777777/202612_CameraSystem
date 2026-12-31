#!/usr/bin/env python3
"""Read-only Studio S25 timing and event reader. Pass a file or the ML/FILM folder."""
import argparse
from pathlib import Path
import json
import re
import sys

KINDS = ("?", "state", "input", "request", "confirmed", "film", "capture",
         "queued", "begin", "pause", "release", "end", "memory", "stop",
         "retry", "skipped", "card")
FIELDS = {
    "crio": ("source_us","destination_us","verify_us","aligned_pairs"),
    "jpegus": ("thumbnail_us","finalize_us"),
    "pair": ("position","deferred_ms"),
    "yieldus": ("samples","maximum_us"),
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
    if version != "S25" or not re.fullmatch(r'E[0-9]{2}',status) or not film.startswith("film="):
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
    if not (0 <= row["pair"]["position"] <= 2 and
            0 <= row["pair"]["deferred_ms"] <= row["wait"] <= row["total"]):
        raise ValueError("inconsistent split/wait")
    row["active_ms"]=row["total"]-row["wait"]
    row["elapsed_ms"]=row["total"]+row["queue"]
    return row

def report(rows):
    """Group clean, completed automatic pairs without mixing transfer modes."""
    groups={}
    for r in rows:
        if (r['code']!='E00' or r['outcome']!=1 or r['paired']!=1 or r['raw']!=1
                or r['resume'] or r['review'] or r['active_ms']<=0):
            continue
        key=(r['film'], int(r['pair']['position']!=0), r['block'], r['chunk'])
        groups.setdefault(key,[]).append(r)
    used=sum(len(g) for g in groups.values())
    print(f"{used} completed pairs of {len(rows)} rows, excluding retries/recovery, incomplete and unpaired jobs")
    for (film,burst,jpg,cr),g in sorted(groups.items()):
        work=sorted(r['active_ms'] for r in g)
        def avg(k):
            return sum(r[k] for r in g)/(1000*len(g))
        print(f"F{film:02d} {'burst' if burst else 'paired'} {jpg//1024}/{cr//1024} KiB n={len(g)}")
        print(f"  mean work {avg('active_ms'):.3f}s, P95 {work[(95*len(g)+99)//100-1]/1000:.3f}s,"
              f" queue {avg('queue'):.3f}s, wait {avg('wait'):.3f}s, elapsed {avg('elapsed_ms'):.3f}s")
        print("  mean stages "+" ".join(f"{k} {avg(k):.3f}s" for k in ('dec','lut','enc','verify','rawms')))
        print(f"  mean handoff {sum(r['pair']['deferred_ms'] for r in g)/(1000*len(g)):.3f}s (in wait),"
              f" peak I/O JPEG {max(r['maxus']['jpeg_io_us'] for r in g)/1000:.3f}ms"
              f" CR2 {max(r['maxus']['cr2_io_us'] for r in g)/1000:.3f}ms")
    return used

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    fmt=parser.add_mutually_exclusive_group()
    fmt.add_argument("--json",action="store_true")
    fmt.add_argument("--trace",action="store_true")
    fmt.add_argument("--summary",action="store_true",help="Group clean paired completions by film, schedule and block sizes")
    args=parser.parse_args()
    paths = [args.path]
    if args.path.is_dir():
        paths=sorted(p for p in args.path.iterdir() if re.fullmatch(r"S25[A-G]?\.LOG",p.name,re.I) and p.is_file())
    rows=[]
    errors=0
    for file in paths:
        with file.open('rb') as fp:
            for i,raw in enumerate(fp,1):
                try:
                    if len(raw)>1664 or not raw.endswith(b'\n'):
                        raise ValueError("invalid length or torn tail")
                    row=parse(raw.decode('ascii'))
                    if args.summary and not all(k in row for k in ('film','block','chunk','dec','lut','enc','verify','rawms')):
                        raise ValueError("incomplete performance record")
                    rows.append(row)
                except ValueError as exc:
                    errors+=1
                    print(f"{file.name} line {i}: {exc}",file=sys.stderr)
    if args.summary:
        count=report(rows)
        return int(errors>0 or count==0)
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
                  f"window={r['pair']['position']} deferred={r['pair']['deferred_ms']}ms "
                  f"release={r['yieldus']['maximum_us']}us({r['yieldus']['samples']})  "
                  f"P95 wheel {bound('wheel')} half {bound('half')}  "
                  f"skipped={r['skipped']} unsaved={r['unsaved']} lost={r['lost']} trim={r['trim']}")
            if args.trace:
                for e in r["trace"]:
                    print(f"  {e['clock_ms']:>10} ms   {e['event']:<11} {e['a']:>8} {e['b']:>8}")
    return int(errors>0 or not rows)

if __name__=="__main__":
    sys.exit(main())
