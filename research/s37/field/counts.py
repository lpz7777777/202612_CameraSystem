"""Check observed counter changes against files. No addresses, camera I/O or image output."""
import json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'tools'))
from check_s21_preview import parse,jpeg_frame,stream
assert __debug__
tag='s37a' if sys.argv[1:]==['--s37a'] else 's37'
out=root/('private/organization/'+tag+'-tests')
def read(p):return json.loads(p.read_text('utf-8-sig'))
def area(row):
    n,b,a=row['read_dims']
    if n==[0,0] and a==[0,0]:return b[0]*(1+b[1])
    return None

def verify(folder):
    e=read(folder/'edges.json')
    h=read(folder/'digic.json')
    j=read(folder/'task.json')['task']
    n=int(j['photo'][4:8])
    p=out/f'post{n}'/j['photo']
    raw=p.with_suffix('.CR2').read_bytes()
    post=p.read_bytes()
    spans,_=parse(raw)
    main,thumb,_,sample=(raw[a:b] for a,b in spans)
    assert main==stream(post) and len(post)==j['wr']
    assert jpeg_frame(thumb)[0][1:3]==(160,120)
    assert jpeg_frame(sample)[0][0]==0xc3
    delta=len(post)-len(main)
    assert e['reason']==1 and not e['summary']['drops'] and not e['counter_drops']
    count=[v for t,v in e['counters']]
    data=dict(frame=n,unstable=h["header"]["unstable"],observed=count,header=delta,raw_size=len(sample),thumb_size=len(thumb),
              input_size=j['rd'],expected_full=j['rd']-delta,
              inferred_old_preview=False,irq_drained=False)
    if len(count)==5:
        first,full,mini,view,again=count
        assert first==len(sample) and mini==again==len(thumb) and full+delta==j['rd']
        rows=[area(r) for r in h['rows'] if r['rd'] and r['wr'] and r['read']==25 and
                  r['write']==18 and r['write_dims']==[[32,431],[48,2],[120,2]]]
        data.update(raw_matches=True,both_thumbnails_match=True,full_plus_header_matches=True)
        if rows and None not in rows:
            # Compare independent first/full and second/preview phases.
            full_end=e['counters'][1][0]
            tail=[r for r in h['rows'] if r['rd'] and r['wr'] and r['write']==22 and
                  r['first_tick']>full_end and r['read_dims']==[[8,215],[1152,7],[1152,7]]]
            caps=[r['write_dims'][1][0]*(r['write_dims'][1][1]+1) for r in sorted(tail,key=lambda r:r['first_tick'])]
            rows=[area(r) for r in sorted(h['rows'],key=lambda q:q['first_tick']) if r['rd'] and r['wr']
                  and r['write']==18 and r['read']==25 and r['write_dims']==[[32,431],[48,2],[120,2]]]
            prefix=caps[:-1]==rows[:-1] and len(caps)==len(rows) and rows[-1]<=caps[-1]
            # These are competing explanations, not proof of page size.
            fits=[k for k in [32,128,512,1024,2048,4096,8192,16384,32768,65536]
                  if ((view+k-1)//k)*k==sum(rows)]
            data.update(r25_segment_lengths=rows,r25_sum=sum(rows),w22_preview_capacities=caps,
                        matching_prefix_and_bounded_tail=prefix,compatible_rounding=fits,
                        inferred_old_preview=bool(prefix and fits),r25_padding=sum(rows)-view)
            assert prefix and 16384 in fits and sum(rows[:-1])<view<=sum(rows)
    return data

if __name__=='__main__':
    reports=[]
    for p in sorted((root/'private/studio-link/samples').glob('*/edges.json')):
        if read(p.parent/'before.json')['build']!=('S37.1' if tag=='s37a' else 'S37'):continue
        result=verify(p.parent)
        print(result)
        reports.append(result)
    assert reports
    (out/'counts.json').write_text(json.dumps(reports,indent=2)+'\n',encoding='utf-8')
