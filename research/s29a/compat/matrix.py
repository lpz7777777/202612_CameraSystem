#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One command, isolated 700D PLAY and Resize observations, no device paths."""
from trial import *
import argparse,concurrent.futures,itertools,traceback,re

def run_case(params):
    try:
        trial(*params)
        return True
    except Exception:
        details=traceback.format_exc()
        print('FAILED',params[1].name,details,flush=True)
        (params[1]/'failure.txt').write_text(details)
        return False

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build',nargs='+',choices=['stock','s28','s29','s29a'],required=True)
    ap.add_argument('--release',type=Path,help='local release override, single build only')
    ap.add_argument('--jobs',type=int,choices=range(1,5),default=2)
    ap.add_argument('--tag',default=time.strftime('run-%Y%m%d-%H%M%S'))
    ap.add_argument('--only',nargs='+',help='case IDs for explicit retests')
    opts=ap.parse_args()
    need(__debug__ and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9-]{0,48}',opts.tag),'tag or assertions')
    need(not opts.release or len(opts.build)==1,'single release only')
    need(len(set(opts.build))==len(opts.build),'duplicate build')
    dest=OUT/opts.tag
    dest.mkdir(exist_ok=False,parents=True)
    with tempfile.TemporaryDirectory(dir=OUT,prefix='cases-') as tmp:
        ws=Path(tmp)
        files=prepare(ws)
        compile_cover(ws)
        todo=[]
        for build in opts.build:
            variant='s28' if build=='stock' else build
            release=(opts.release or ROOT/f'build/700D.115-{variant}').resolve()
            need(release.is_relative_to(ROOT) and (release/'autoexec.bin').is_file(),'local build '+str(release))
            observer=build in ('s29','s29a')
            for label,paired,op in itertools.product(('base','studio','compact'),(False,True),('play','resize')):
                name='-'.join((build,label,'pair' if paired else 'jpg',op))
                if not opts.only or name in opts.only:
                    todo.append((ws,dest/name,build,release,observer,label,paired,op))
        names=[a[1].name for a in todo]
        need(not opts.only or sorted(opts.only)==sorted(names),'unknown case ID')
        (dest/'manifest.json').write_text(json.dumps(dict(inputs=files,cases=names),indent=2)+'\n')
        with concurrent.futures.ProcessPoolExecutor(max_workers=opts.jobs) as pool:
            done=list(pool.map(run_case,todo))
        print('COMPLETE',dest,len(todo),'cases',sum(done),'observations',flush=True)
        need(all(done),'see failure.txt')
    if not opts.only:
        from check import check
        check([opts.tag],opts.build,dest/'observations.json',opts.release)

if __name__=='__main__':main()
