#!/usr/bin/env python3
"""Audit completed local telemetry. No USB, SDK, memory reads or remote calls."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'private/organization/s36-tests/memory'
SAMPLES = ROOT/'private/studio-link/samples'
BODY, REMOTE, WARN = 16*1024, 17*1024, 20*1024
STAGES = ('handoff', 'canon_done', 'idle')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def load(folder):
    return tuple(json.loads((folder/(f+'.json')).read_text(encoding='utf-8-sig'))
                 for f in ('before','heap','native','pixels'))


def sample(before, heap, native, pixels):
    a,b = heap['header'],native['header']
    require(a['magic']==0x33334853 and a['mask']==511, 'heap identity or coverage')
    require(b['magic']==0x34344853 and b['slots']==7 and b['version']==pixels['version']==1,
            'unexpected format')
    require(before['file']==a['before']==b['before'] and a['file']==a['before']%9999+1,
            'not the next exposure')
    require(all(a[k]==b[k]==pixels[k] and a[k] > 0 for k in ('file','seq','serial'))
            and a['seq']==before['lab_seq']+1,'mixed job')
    require(b['mask'] & 0x2c == 0x2c, 'missing sample')
    cache = pixels['cache']
    n,h = native['phases'],heap['phases']
    for i,k in enumerate(STAGES):
        entry = cache[k]
        require(isinstance(entry,list) and len(entry)==2 and all(type(t) is int and t>=0 for t in entry)
                and sum(entry)<=640,'invalid or missing list counter')
        v = n[k]
        require(v['valid'] and not v['flags'] and v['file']==(a['file'] if i else a['before'])
                and v['serial']==a['serial']-(i==0),'stale stage')
        require(all(v[x]==h[k][x] for x in ('small','used_count')), 'counter drift')
        require(0 < v['max_free'] <= v['small'] <= v['max_free']*v['free_count'], 'bad free counters')
        for x in ('count','bytes'):
            require(sum(v[name+'_'+x] for name in ('chunk','suite','other'))==v['used_'+x],
                    'native accounting')
    first,done,idle = (n[k] for k in STAGES)
    total = first['small'] + first['used_bytes']
    require(all(n[k]['used_bytes'] + n[k]['small'] == total for k in STAGES), 'pool changed')
    p0,p1,p2 = (h[k]['used_peak'] for k in STAGES)
    require(0 < p0 <= p1 <= p2 <= total and all(h[k]['used_peak'] >= n[k]['used_bytes'] for k in STAGES),
            'bad peak history')
    require(first['ms'] <= done['ms'] <= idle['ms'], 'not one sequence')
    # used_peak is a boot maximum. Equality cannot identify the peak within
    # this exposure, even if the exact same maximum happened a second time.
    peak = first['small']-(total-p1) if p1>p0 else None
    net = first['small']-done['small']
    counts = [done[k+'_count']-first[k+'_count'] for k in ('suite','chunk','other')]
    floor = sum(x*y for x,y in zip(counts,(40,56,64)))
    bins = [done[k]-first[k] for k in ('other_le40','other_48','other_56','other_64_80')]
    tails = [done[k+'_bytes']-first[k+'_bytes']-count*size
             for k,count,size in zip(('suite','chunk','other'),counts,(40,56,64))]
    pre,post,end = (cache[k] for k in STAGES)
    compatible = (pre[1]==post[1]==0 and post[0]-pre[0]==3 and counts[0]==counts[2]==3
                  and counts[1]>=3 and bins==[0,0,0,3]
                  and all(not x%8 and 0<=x<=16*n for x,n in zip(tails,counts)))
    return dict(build=before['build'], number=a['file'], seq=a['seq'], serial=a['serial'],
                handoff_ms=first['ms'], idle_ms=idle['ms'], pool=total,
                first=first['small'], before_status_delta=before['small']-first['small'],
                cache=[pre,post,end], above90_at_handoff=pre[0]>90,
                stable_nodes_delta=sum(end)-sum(pre),
                capture_bytes=net, counts=counts, fits=compatible,
                tail_bytes=net-floor if compatible else None,
                new_capture_peak=peak, new_post_peak=p2>p1,
                at_job_end_bytes=first['small']-a['end_free'] if a['end_free'] else None,
                open_bytes=done['small']-h['jpeg_open']['small'],
                idle=idle['small'], max_free=idle['max_free'], idle_fragment=idle['small']-idle['max_free'],
                after=done['small']-idle['small'])


def forecast(initial, increments, threshold):
    # Limit scenarios to the pre-trim interval. No extrapolation across the
    # first possible replacement and no inference about actual node lifetimes.
    available = initial
    first_below = None
    for j in range(1,33):
        if available<threshold:
            return dict(allowed=j-1, stop_before=j, remaining=available, first_peak_at_or_below16=first_below)
        delta,peak = increments[(j-1)%len(increments)]
        if peak is not None and available-peak <= BODY and first_below is None:
            first_below = j
        if j==32: break
        available -= delta
    return dict(allowed=None, stop_before=None, reached_possible_trim=True, first_peak_at_or_below16=first_below)


def summarize(rows):
    result = dict(numbers=[r['number'] for r in rows], initial=rows[0]['first'],
                  peak_cache=max(r['cache'][k][0] for r in rows for k in range(3)),
                  capture=sum(r['capture_bytes'] for r in rows),
                  after=sum(r['after'] for r in rows),
                  maximum_gap=max(r['idle_fragment'] for r in rows))
    # A missing peak does not become zero. Do not join captures across a reboot.
    if (rows[0]['cache'][0]==[0,0] and rows[0]['serial']==1
            and all(not r['before_status_delta'] and r['fits'] and not r['after'] and r['cache'][1]==r['cache'][2]
                    and not r['new_post_peak'] for r in rows)):
        values = [(r['capture_bytes'],r['new_capture_peak']) for r in rows]
        if any(v is None for _,v in values):
            values = [(v,None) for v,_ in values]
        result.update(minimum17=forecast(result['initial'],[(480,None)],REMOTE),
                      cycle17=forecast(result['initial'],values,REMOTE),
                      cycle20=forecast(result['initial'],values,WARN))
    return result


def same_run(prev, curr):
    return (prev['build']==curr['build'] and prev['pool']==curr['pool'] and
            curr['number']==prev['number']%9999+1 and prev['seq']+1==curr['seq'] and
            prev['serial']+1==curr['serial'] and prev['idle_ms']<=curr['handoff_ms'] and
            prev['idle']==curr['first'] and prev['cache'][2]==curr['cache'][0])


def selftest(data):
    for index,keys,bad in [(2,('header','mask'),0), (1,('header','file'),0),
                           (3,('cache','handoff'),None), (3,('cache','idle'),[640,1]),
                           (3,('serial',),0), (2,('phases','idle','max_free'),999999),
                           (2,('phases','canon_done','small'),0), (1,('phases','idle','used_peak'),0)]:
        parts = deepcopy(data)
        d = parts[index]
        for k in keys[:-1]: d = d[k]
        d[keys[-1]] = bad
        try: sample(*parts)
        except ValueError: continue
        raise AssertionError('did not reject '+str(keys))
    parts = deepcopy(data)
    h = parts[1]['phases']
    h['handoff']['used_peak'] = h['canon_done']['used_peak']
    assert sample(*parts)['new_capture_peak'] is None
    assert forecast(REMOTE,[(480,None)],REMOTE)['allowed']==1
    assert forecast(REMOTE-8,[(480,None)],REMOTE)['allowed']==0
    print('PASS 8 invalid samples, unchanged high-water mark and threshold boundary')


def main():
    assert __debug__
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--s36', action='store_true',help='audit locally saved S36 samples only')
    args = parser.parse_args()
    runs, skipped = [], []
    for folder in sorted(SAMPLES.iterdir()):
        if not folder.is_dir() or not (folder/'before.json').is_file(): continue
        before = json.loads((folder/'before.json').read_text(encoding='utf-8-sig'))
        if before['build'] not in (('S36','S36.1') if args.s36 else ('S35','S35.1')): continue
        try:
            row = sample(*load(folder))
        except (OSError,KeyError,ValueError,TypeError) as e:
            skipped.append(dict(folder=folder.name,reason=type(e).__name__))
            continue
        if not runs:
            selftest(load(folder))
        if not runs or not same_run(runs[-1][-1],row): runs.append([])
        runs[-1].append(row)
    require(runs,'no complete local reports')
    summaries = [summarize(rows) for rows in runs]
    if not args.s36:
        assert [x['numbers'] for x in summaries]==[list(range(3221,3226)),list(range(3226,3230))]
        assert [(r['capture'],r['after'],r['peak_cache']) for r in summaries]==[(2680,0,15),(2152,0,12)]
        assert [(r['cycle17']['allowed'],r['cycle17']['first_peak_at_or_below16']) for r in summaries]==[(25,24),(24,23)]
    OUT.mkdir(exist_ok=True,parents=True)
    dest = OUT/('field36.json' if args.s36 else 'field35.json')
    dest.write_text(json.dumps(dict(summary=summaries,runs=runs,skipped=skipped),indent=2)+'\n',encoding='utf8')
    for r in summaries: print(r)
    print('Complete samples:',sum(map(len,runs)), 'excluded:',len(skipped))
    if skipped: print('Excluded samples are unknown, not zero. See',dest.name)


if __name__=='__main__':
    main()
