"""S31/S32/S33/S34/S35/S35.1/S36/S36.1/S37/S37.1/S38/S38.1/S39 one explicit sample per invocation. Default operation is read-only."""
from pathlib import Path
import argparse, json, time
import link_client as link
import remote, review

def report(folder,name,obj):
    link.persist(folder,name,json.dumps(obj,indent=2,ensure_ascii=False).encode('utf8'))

def run(backend,capture,expected=None,film=None,probe=False,originals=False):
    with remote.connection(backend) as session:
        before=session.status()
        visible=link.public_result({'status':before})['status']
        if before.get('build') in ('S36','S36.1','S37','S37.1','S38','S38.1','S39') and 'why' in visible:
            import sample36
            visible['reason_text']=sample36.why(visible)
        link.guard(not originals or (capture and probe and before.get('build') in ('S37','S37.1','S38','S38.1','S39')),'原始备份仅限本次 S37 或更高版本专项试拍')
        if not capture:
            print(json.dumps(visible,ensure_ascii=False))
            return
        link.guard(before.get('build') in ('S31','S32','S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39') and before.get('lab')==3 and before.get('persistent')==1,
                   '请先在机身开启长期 USB 试拍 Test+。')
        link.guard(not review.low_headroom(before),'小堆不足 17 KiB，未发快门。等显影和写卡完成后正常重启。')
        link.guard(review.can_capture(visible) and before['file']==expected and before['film']==film,
                   '文件编号、胶卷或相机状态已变化，未发快门。')
        link.guard(session.info(1019) is None,'请先核验更新并清理暂存包。')
        folder=link.folder('samples')
        print(folder,flush=True)
        report(folder,'before.json',visible)
        permit=remote.handoff(session,before,probe)
    # No fallbacks, no repeat, and no shutter on the camera-side request.
    review.capture_once(before,True,permit)
    print('Canon accepted the single exposure request.',flush=True)
    number=expected%9999+1
    until=time.monotonic()+175
    with remote.connection(backend) as session:
        last=None
        while time.monotonic()<until:
            s=session.status()
            link.guard(s.get('token')==before['token'] and s.get('lab')==3 and s['build']==before['build']
                       and s['uptime_ms']>=before['uptime_ms'],'相机会话改变，先核对机身。')
            status=link.public_result({'status':s})['status']
            with (folder/'progress.jsonl').open('a',encoding='utf-8') as out:
                print(json.dumps(status),file=out)
            stats=[s.get(k) for k in ('file','state','progress','cr2','busy','error','small','wait','stage','tries')]
            if stats!=last: print(stats,flush=True)
            last=stats
            link.guard(s['file'] in (expected,number) and not s['error'],'照片号异常或显影失败。')
            if s['file']==number and not s['busy'] and not s['paused'] and s['state']==3 and s['progress']==100:
                break
            time.sleep(3)
        else:
            raise RuntimeError('未确认完成。已停止，未补拍。')
        j=link.connected(session,'logs')
        r=j['rows'][-1]
        link.guard(r['photo']==f'IMG_{number:04d}.JPG' and r['code']=='E00' and r['state']==3 and
                   r['film']==film and r['pct']==100,'最新日志或照片不相符，已停止。')
        print(r['photo'],r['code'],r['total'],r['rawms'],r.get('cr30'))
        report(folder,'task.json',dict(logs=j['path'],task=r))
    data=review.read_jpeg(number)
    link.guard(len(data)==r['wr'],'成片长度不符。')
    photo=review.Photo(data)
    report(folder,'jpeg.json',dict(file=r['photo'],sha256=link.sha(data).hex(),size=len(data),
                                  dimensions=[photo.width,photo.height]))
    print('Verified JPEG',photo.width,photo.height,link.sha(data).hex())
    if probe or before['build'] in ('S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39'):
        import digic
        with remote.connection(backend) as session:
            s=session.status()
            link.guard(s['token']==before['token'] and s['file']==number,'采样会话改变。')
            link.guard(s['lab_seq']==permit[1] and s['build']==before['build'],'采样序号改变。')
            if probe:
                d=digic.read(session,permit[1],s['build'])
                report(folder,'digic.json',d)
                print('EDMAC',d['header'])
                if s['build'] in ('S36','S36.1','S37','S37.1','S38','S38.1','S39'):
                    import sample36
                    edge=sample36.read(session,d['header'],s['build'])
                    report(folder,'edges.json',edge)
                    print('JPEG phases',edge['summary'])
            if s['build'] in ('S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39'):
                h=digic.heap(session.call(6,digic.HEAP33,0,digic.NHEAP),permit[1],expected,number)
                report(folder,'heap.json',h)
                if s['build'] in ('S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39'):
                    import sample34
                    owner=sample34.read(session,permit[1],expected,number)
                    report(folder,'native.json',owner)
                    print('Owners',[(k,v.get('suite_count'),v.get('chunk_count'),v.get('other_count')) for k,v in owner['phases'].items()])
                    if s['build'] in ('S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39'):
                        import sample35
                        px=sample35.read(session,h['header'],probe and d['header']['reason']==1)
                        report(folder,'pixels.json',px)
                        print('Grid',px['mask'],px['refmask'],'cache',px['cache'])
                if probe and s['build'] in ('S37','S37.1','S38','S38.1','S39') and d['header']['reason']==1:
                    import sample37
                    sample37.read(session,h['header'],folder,originals)
                print('Heap',[(k,v['small'],v['used_count']) for k,v in h['phases'].items()])
    return folder

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument('--backend',choices=['wpd','wia'],default='wpd')
    cli.add_argument('--capture-one',action='store_true')
    cli.add_argument('--after',type=int)
    cli.add_argument('--film',type=int)
    cli.add_argument('--probe-digic',action='store_true',help='S32/S33/S34/S35/S35.1/S36/S36.1/S37/S37.1/S38/S38.1/S39 only. Sample EDMAC during this one shot.')
    cli.add_argument('--source-pair',action='store_true',help='S37 explicit probe only. Locally save just-created base JPEG + CR2 backups.')
    args=cli.parse_args()
    if args.source_pair and not args.probe_digic:cli.error('Only available during a probe.')
    if args.probe_digic and not args.capture_one:cli.error('Probe needs one explicit shot.')
    if args.capture_one and (not args.after or args.film not in range(1,11)):
        cli.error('Specify --after FILE_NUMBER and --film ID before an exposure.')
    try:
        run(args.backend,args.capture_one,args.after,args.film,args.probe_digic,args.source_pair)
    except (ValueError,KeyError,OSError,RuntimeError,IndexError) as e:
        raise SystemExit(str(e))
