"""S32, offline. Strict direction classification consistent with S29.1."""
import sys,json
from pathlib import Path
from collections import Counter
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'tools'))
from s29a_trace import direction
def classify(entry):
    second=entry['read']==13
    i3,i5,i6,w=entry['shadow']
    mask=1|(32 if second else 2)*entry['rd']|(64 if second else 4)*entry['wr']
    dims=[a+b*65536 for a,b in entry['read_dims']+entry['write_dims']]
    row=[entry['first_tick'],0,mask,i3,i5,0 if second else w,i6,w if second else 0]+([0]*6+dims if second else dims+[0]*6)
    return dict(tick=entry['first_tick'],samples=entry['samples'],**direction(row,second))
def summarize(p):
    record=json.loads(p.read_text('utf8'))
    head=record['header']
    rows=[classify(r) for r in record['rows']]
    counts=Counter()
    for r in rows:counts[r['path']+' '+r['kind']]+=r['samples']
    return dict(samples=dict(counts),header=head,rows=rows)
if __name__=='__main__':
 for source in sys.argv[1:]:
    p=Path(source)
    out=summarize(p)
    print(json.dumps(out,indent=2))
