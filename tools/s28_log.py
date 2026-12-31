#!/usr/bin/env python3
"""Read-only Studio S28 timing and event reader. Pass a file or the ML/FILM folder."""
import argparse
from pathlib import Path
import json
import re
import sys

KINDS = ("?", "state", "input", "request", "confirmed", "film", "capture",
         "queued", "begin", "pause", "release", "end", "memory", "stop",
         "retry", "skipped", "card")
FIELDS = {
    "cr37": ("build_reads","build_writes","verify_reads","verify_targets","aligned_writes","read_slow","write_slow","check_slow","read_max_us","write_max_us"),
    "jp30": ("layout","fallback_mask","free_kib","region_kib","reads","writes","checks","discarded_rows","redo_ms"),
    "cr30": ("stop_mask","last_pages","trim_mask","reclaimed_kib","free_kib","region_kib","build_runs","verify_runs"),
    "play": ("drops","resumes","refused","released_bytes"),
    "passio": ("aligned","build_read_us","verify_read_us","shifted_bytes"),
    "pace": ("sleeps","credits","sleep_ms","settled"),
    "alloc": ("lut_parts","pressure_ms","failure_stage","failure_small","failure_region","before_small","during_small"),
    "stream": ("split","jpeg_done_ms"),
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
    if version != "S28" or not re.fullmatch(r'E[0-9]{2}',status) or not film.startswith("film="):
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
    needed={'total','queue','batch','wait','tries','state','paired','raw','trace','resume','pending','trim','skipped','lost','unsaved','ticket','job','recipe','outcome','review'} | (set(FIELDS)-{"play","jp30","cr30","cr37"})
    if ('jp30' in row)!=('cr30' in row):
        raise ValueError("incomplete S30 metrics")
    if "jp30" in row and (not 0<=row['jp30']['layout']<=3 or
        not 0<=row['cr30']['last_pages']<=8 or
        min(*row['jp30'].values(),*row['cr30'].values())<0):
        raise ValueError("invalid S30 metrics")
    if "play" in row and min(row["play"].values())<0:
        raise ValueError("invalid playback counters")
    if "cr37" in row and ("cr30" not in row or min(row["cr37"].values())<0):
        raise ValueError("invalid S37 metrics")
    if not needed.issubset(row):
        raise ValueError("incomplete record")
    if not (0 <= row["pair"]["position"] <= 2 and
            0 <= row["pair"]["deferred_ms"] <= row["wait"] <= row["total"]):
        raise ValueError("inconsistent split/wait")
    if not (0<=row['batch']<=8 and min(row['pace'].values())>=0):
        raise ValueError('invalid transfer window or pacing')
    ab=row["alloc"]
    if ab['lut_parts'] not in (0,1,*range(3,12)):
        raise ValueError('invalid LUT page count')
    if not 0<=ab["pressure_ms"]<=row["wait"] or any(v<0 for v in ab.values()):
        raise ValueError("invalid memory diagnostics")
    io=row["passio"]
    if any(x<0 for x in (row["queue"], *io.values(), *row["crio"].values(), *row["stream"].values())):
        raise ValueError("negative transfer size or timer")
    if (io["aligned"] not in (0,1) or row["stream"]["split"] not in (0,1) or
            io["build_read_us"]+io["verify_read_us"]!=row["crio"]["source_us"] or
            not 0<=row["stream"]["jpeg_done_ms"]<=row["total"]):
        raise ValueError("inconsistent S28 transfer or completion times")
    row["active_ms"]=row["total"]-row["wait"]
    row["elapsed_ms"]=row["total"]+row["queue"]
    stamp=row["stream"]["jpeg_done_ms"]
    row["jpeg_elapsed_ms"]=row["queue"]+stamp if stamp else None
    return row

def report(rows):
    """Group clean, completed automatic pairs without mixing transfer modes."""
    groups={}
    def complete(r):
        return r['code']=='E00' and r['raw']==1 and r['paired']==1 and r['outcome']==1
    recoveries=[r for r in rows if r['resume'] or r['tries'] or r['alloc']['pressure_ms']]
    if recoveries:
        print(f"Recovered/retried tasks {len(recoveries)}, pairs complete {sum(map(complete,recoveries))}/{sum(r['paired']==1 for r in recoveries)}")
        for r in recoveries:
            a=r['alloc']
            print(f"  {r['photo']} {r['code']} raw={r['raw']} resume={r['resume']} tries={r['tries']}"
                  f" parts={a['lut_parts']} pressure={a['pressure_ms']}ms stage={a['failure_stage']}"
                  f" small={a['failure_small']} region={a['failure_region']}")
    for r in rows:
        if (r['code']!='E00' or r['outcome']!=1 or r['paired']!=1 or r['raw']!=1
                or r.get('reopen',0) or r['resume'] or r['review'] or r['tries'] or r['alloc']['pressure_ms'] or r['active_ms']<=0):
            continue
        key=('jp30' in r,r['film'], int(r['pair']['position']!=0), r['block'], r['chunk'], r['passio']['aligned'])
        groups.setdefault(key,[]).append(r)
    used=sum(len(g) for g in groups.values())
    print(f"{used} completed pairs of {len(rows)} rows, excluding reopens/retries/recovery, incomplete and unpaired jobs")
    for (s30,film,burst,jpg,cr,align),g in sorted(groups.items()):
        work=sorted(r['active_ms'] for r in g)
        def avg(k):
            return sum(r[k] for r in g)/(1000*len(g))
        print(f"{'S30+' if s30 else 'pre-S30'} F{film:02d} {'burst' if burst else 'paired'} {jpg//1024}/{cr//1024} KiB align={align} n={len(g)}")
        if s30:
            print(f"  JPEG split pages {sum(r['jp30']['layout']==2 for r in g)}/{len(g)}, "
                  f"CR2 end eight pages {sum(r['cr30']['last_pages']==8 for r in g)}/{len(g)}, "
                  f"cache released {sum(r['cr30']['reclaimed_kib']>0 for r in g)}/{len(g)}")
            print(f"  mean CR2 work {sum(sum(r['crpart'].values()) for r in g)/len(g)/1000:.3f}s "
                  f"(rawms below includes wait)")
        print(f"  mean work {avg('active_ms'):.3f}s, P95 {work[(95*len(g)+99)//100-1]/1000:.3f}s,"
              f" queue {avg('queue'):.3f}s, wait {avg('wait'):.3f}s, elapsed {avg('elapsed_ms'):.3f}s")
        print("  mean stages "+" ".join(f"{k} {avg(k):.3f}s" for k in ('dec','lut','enc','verify','rawms')))
        print(f"  mean CR2 pages {sum(r['batch'] for r in g)/len(g):.1f},"
              f" scheduler sleep {sum(r['pace']['sleep_ms'] for r in g)/len(g)/1000:.3f}s,"
              f" I/O credits {sum(r['pace']['credits'] for r in g)}")
        stamps=[r["jpeg_elapsed_ms"] for r in g if r["jpeg_elapsed_ms"] is not None]
        if stamps:
            print(f"  mean enqueue to JPEG {sum(stamps)/(1000*len(stamps)):.3f}s ({len(stamps)} measured)")
        times=[sum(r["passio"][k] for r in g)/len(g)/1e6 for k in
               ("build_read_us","verify_read_us","shifted_bytes")]
        print(f"  mean CR2 source reads build {times[0]:.3f}s, check {times[1]:.3f}s,"
              f" shifted {times[2]:.3f} MB, split JPEG {sum(r['stream']['split'] for r in g)}/{len(g)}")
        print(f"  split LUT {sum(r['alloc']['lut_parts']>1 for r in g)}/{len(g)},"
              f" minimum end-of-stage small heap {min(r['alloc']['during_small'] for r in g)} B")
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
    fmt.add_argument("--summary",action="store_true",help="Group clean paired completions by film, schedule, block sizes and CR2 read mode")
    args=parser.parse_args()
    paths = [args.path]
    if args.path.is_dir():
        paths=sorted(p for p in args.path.iterdir() if re.fullmatch(r"S28[A-G]?\.LOG",p.name,re.I) and p.is_file())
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
        return int(errors>0 or not rows)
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
                  f"LUT parts={r['alloc']['lut_parts']} memory wait={r['alloc']['pressure_ms']}ms "
                  f"memory stage={r['alloc']['failure_stage']} small={r['alloc']['failure_small']} "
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
