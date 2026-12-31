#!/usr/bin/env python3
"""Run the pinned S31 virtual suite without opening USB or physical cards."""
import argparse
import concurrent.futures
import json
from pathlib import Path
import subprocess
import sys
import time

from body import OUTPUT, ROOT, Release, check

CASES = ("boot","upgrade","photo play","photo shelf","photo cr2","panel","loop","handoff")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--jobs",type=int,choices=range(1,9),default=4)
    cli.add_argument("--extra",action="store_true",help="Also replay repeated interruption, shutdown, cancellation and changed copies")
    args=cli.parse_args()
    check(not sys.flags.optimize and sys.platform.startswith("linux"),"WSL with assertions enabled required")
    release=Release("s31")
    out=OUTPUT/"suite"/release.core[:12]
    out.mkdir(parents=True,exist_ok=True)
    cases=list(CASES)
    if args.extra:
        cases.extend("photo "+c for c in ("repeat","halt","cancel","jpg","raw"))
    data=dict(autoexec=release.core,tests={},passed=False)
    print("S31",release.core,out,flush=True)

    def record():
        p=out/"summary.json"
        temp=p.with_suffix(".part")
        temp.write_text(json.dumps(data,indent=2)+"\n")
        temp.replace(p)

    def test(name):
        log=out/(name.replace(" ","-")+".log")
        script=Path(__file__).resolve().with_name("virtual.py")
        with log.open("w") as f:
            start=time.monotonic()
            rc=subprocess.run([sys.executable,"-Bu",script,*name.split()],cwd=ROOT,
                              stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT).returncode
            secs=round(time.monotonic()-start,1)
        print("PASS" if rc==0 else "FAIL",name,secs,flush=True)
        return dict(status=rc,elapsed=secs,log=log.name)

    record()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending={pool.submit(test,case):case for case in cases}
        for task in concurrent.futures.as_completed(pending):
            data["tests"][pending[task]]=task.result()
            record()
    release.check()
    data["passed"]=all(t["status"]==0 for t in data["tests"].values())
    record()
    check(data["passed"],"See individual logs in "+str(out))


if __name__=="__main__":
    main()
