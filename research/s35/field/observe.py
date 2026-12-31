"""S35 offline observation. Don't assign transfers by inactive shadow fields."""
import json,sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'s34/field'))
import geometry
def size(d):
    (xn,yn),(xb,yb),(xa,ya)=d
    return (xn*xa+xb)*(yn*(ya+1)+yb+1)
def classify(r):
    rd=r['read'];wr=r['write']
    i3,i5,i6,w=r['shadow']
    index={28:10,13:5,25:7}[rd]
    matches=[link for link,value in [(3,i3),(5,i5),(6,i6)] if r['rd'] and value==index]
    both=r['wr'] and r['rd']
    dims_r=size(r['read_dims']) if r['rd'] else None
    dims_w=size(r['write_dims']) if r['wr'] else None
    if len(matches)>1:route='ambiguous'
    elif both and (rd,wr)==(28,22) and matches==[3] and w==5:route='encode-candidate'
    elif both and (rd,wr)==(28,21) and matches==[3] and w==3:route='side-candidate'
    elif both and (rd,wr)==(25,18) and matches==[5] and w==3:route='decode-candidate'
    elif both and matches==[6] and w==6:route='copy-candidate'
    elif not both:route='one-sided'
    else:route='unclassified'
    return dict(begin=r['first_tick'],end=r['last_tick'],n=r['samples'],pair=[rd,wr],
                match=matches,out=w if r['wr'] else None,rd_bytes=dims_r,wr_bytes=dims_w,
                route=route,edge_links=r['edge_links'],edge_tick=r['edge_tick'],
                flags=[hex(r['rflags']),hex(r['wflags'])],half=(dims_r==17915904) if rd==28 else (dims_w==17915904 and wr==20))
def summarize(path):
    d=json.loads(path.read_text('utf-8-sig'))
    h=d['header']
    assert h['magic']==0x3533504a and h['period']==1000 and len(d['rows'])==h['rows']
    counts=Counter()
    rows=[classify(r) for r in d['rows']]
    for row in rows:
        counts[row['route']]+=row['n']
    complete=h['reason']==1 and h['ticks']==5000 and not (h['odd'] or h['drops'] or h['unstable'])
    return dict(source=path.parent.name,complete=complete,header=h,bounds=geometry.compare(d),details=d["details"],by_pair_samples=dict(counts),rows=rows)
if __name__=='__main__':
    for name in sys.argv[1:]:
        path=Path(name)
        result=summarize(path)
        (path.parent/'geometry.json').write_text(json.dumps(result,indent=2)+'\n')
        print(result['source'],result['header'])
        for x in result['rows']:print(*x.values())
