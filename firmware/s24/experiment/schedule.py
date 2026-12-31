#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single-worker offline replay, in integer milliseconds, from the S23 archive."""
from pathlib import Path
import argparse
from dataclasses import dataclass
import re
from statistics import mean,median


@dataclass(frozen=True)
class Job:
    name:str
    arrival:int
    gap:int
    jpeg:int
    raw:int
    queue:int
    wait:int
    stages:tuple


def read(path):
    lines=path.read_text(encoding="ascii").splitlines()
    assert len(lines)==4
    jobs=[]
    prev=0
    for num,line in enumerate(lines,3141):
        record=line.split()
        assert record[:4]==["S23",f"B:/DCIM/100CANON/IMG_{num}.JPG","film=06","E00"]
        v=dict(x.split("=",1) for x in record[4:])
        assert all(int(v[k])==1 for k in ("paired","raw","outcome"))
        assert not any(int(v[k]) for k in ("reopen","resume","review","tries"))
        phases=tuple(int(v[k]) for k in ("dec","lut","enc","verify","publish","wait"))
        raw=int(v["rawms"])
        total=int(v["total"])
        assert abs(raw-sum(map(int,v["crpart"].split("/"))))<20
        assert 0<sum(phases)<=total-raw
        # The S23 logger serializes event ID and timestamp in hex.
        # The first job's start was clipped from the ring. Reconstruct it
        # from completion and total, including the tiny receipt overhead.
        events=[tuple(int(k,16) for k in item.split(".")) for item in v["trace"].split(",") if item]
        end,= [t for t,event,result,_ in events if event==11 and result==3]
        starts=[t for t,event,_,stock in events if event==8 and stock==6]
        start=starts[0] if starts else end-total
        # Successful journal retirement occurs between ST_EV_END and
        # lab_record. 23 to 26 ms in these three unclipped jobs.
        assert -2<=total-(end-start)<50
        if jobs:
            gap=start-prev
            assert 0<=gap<=100
        else:
            gap=0
            zero=start
        prev=start+total
        q=int(v["queue"])
        jobs.append(Job(str(num),start-zero-q,gap,total-raw,raw,q,int(v["wait"]),phases))
    return jobs


def simulate(jobs,batch,cost=0):
    """Each group starts a new JPEG only if it has already arrived."""
    t=0
    log={}
    timeline=[]
    i=0
    while i<len(jobs):
        pending=[]
        while i<len(jobs) and len(pending)<batch:
            job=jobs[i]
            if pending and job.arrival>t+job.gap:
                break
            t=max(t+job.gap,job.arrival)
            t+=job.jpeg
            timeline.append("J"+job.name)
            pending.append((job,t-job.arrival))
            i+=1
        for job,jpeg in pending:
            if len(pending)>1:
                t+=cost
            t+=job.raw
            timeline.append("R"+job.name)
            log[job.name]=(jpeg,t-job.arrival)
    return log,t,timeline


def compare(path):
    jobs=read(path)
    print("All durations in ms. Zero = first developer start.")
    print("shot arrival gap dec lut enc verify publish wait other JPEG RAW")
    for j in jobs:
        print(j.name,j.arrival,j.gap,*j.stages,j.jpeg-sum(j.stages),j.jpeg,j.raw)
    assert all(j.arrival<jobs[0].jpeg for j in jobs)
    ref,wall,_=simulate(jobs,1)
    assert all(ref[j.name]==(j.queue+j.jpeg,j.queue+j.jpeg+j.raw) for j in jobs)
    for n in (1,2,3,4):
        result,time,order=simulate(jobs,n)
        assert time==wall
        print("Batch",n,*order)
        for name,(jpeg,pair) in result.items():
            print(name,jpeg,pair,"JPEG saved",ref[name][0]-jpeg,"RAW delayed",pair-ref[name][1])
        print("Mean JPEG",mean(x for x,_ in result.values()),"mean pair",mean(y for _,y in result.values()),
              "wall",time,"worst RAW delay",max(x[1]-ref[k][1] for k,x in result.items()))
    # Explicit sensitivity test. No additional flash writes are assumed free here.
    for extra in (int(median(j.gap for j in jobs[1:])),250,1000):
        for n in (2,4):
            result,time,_=simulate(jobs,n,extra)
            print("Batch",n,"extra ms per deferred CR2",extra,"wall",time,
                  "last JPEG saved",ref[jobs[-1].name][0]-result[jobs[-1].name][0])


def count(path):
    text=path.read_text()
    interpolation=re.findall(r"subtile=128 number=(\d+)\r?\n[^\n]*\r?\nhalo_positions=(\d+) constant=(\d+)\r?\nPASS ([0-9a-f]{64})",text)
    assert [int(r[0]) for r in interpolation]==list(range(3141,3145))
    positions=sum(int(r[1]) for r in interpolation)
    flat=sum(int(r[2]) for r in interpolation)
    assert positions==4*5184*432 and 0<=flat<=positions
    print("Halo positions",positions,"constant",flat,"fraction %.3f%%"%(100*flat/positions))
    pat=r"subtile=(\d+) number=(\d+)\r?\n[^\n]*\r?\nphoto_pixels=(\d+) original_mix=(\d+) candidate_mix=(\d+) tiles=(\d+) runs=(\d+)\r?\nPASS ([0-9a-f]{64})"
    rows=re.findall(pat,text)
    assert len(rows)==12
    hashes={row[0]:row[-1] for row in interpolation}
    for x in rows:
        assert hashes.setdefault(x[1],x[-1])==x[-1]
    for size in (64,32,16):
        selected=[tuple(map(int,row[1:-1])) for row in rows if int(row[0])==size]
        assert [r[0] for r in selected]==list(range(3141,3145))
        _,pixels,before,after,coarse,runs=map(sum,zip(*selected))
        assert pixels==4*5184*3456 and before>=after and runs>=coarse
        print("Subtile",size,"pixels",pixels,"old",before,"new",after,
              "saved",before-after,"mix %.3f%% frame %.3f%% extra runs %.3f%%" %
              (100*(1-after/before),100*(before-after)/pixels,100*(runs/coarse-1)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    base=Path(__file__).resolve().parents[3]/"private/organization"
    parser.add_argument("--source",type=Path,default=base/"s23-field/card/ML/FILM/S23.LOG")
    parser.add_argument("--counts",type=Path)
    args=parser.parse_args()
    compare(args.source)
    if args.counts:
        count(args.counts)
