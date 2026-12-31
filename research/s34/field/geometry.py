"""Compare the S34 active samples with the local 700D.115 controller runs.
Bounds include holes, and are relative. They do not establish pointer ownership.
"""
from pathlib import Path
import json

def span(dims,steps):
    """Constant-space algebra equivalent to the visits in s32/encoder/verify.py."""
    (nx,ny),(xb,yb),(xa,ya)=dims
    ob,pb,oa,pa,last=steps
    def repeat(count,stride):
        end=(count-1)*stride
        return min(0,end),max(0,end)
    blocks=[]
    pos=0
    for groups,y,after_a in ((ny,ya,pa),(1,yb,pb)):
        if not groups:continue
        a=xa+y*(xa+oa)+after_a
        b=xb+y*(xb+ob)+last
        step=nx*a+b
        low,high=repeat(groups,step)
        for count,width,pitch,xstep,start in ((nx,xa,xa+oa,a,0),(1,xb,xb+ob,b,nx*a)):
            if not count or not width:continue
            xl,xh=repeat(count,xstep)
            yl,yh=repeat(y+1,pitch)
            blocks.append((pos+start+low+xl+yl,pos+start+high+xh+yh+width))
        pos+=groups*step
    if not blocks:return None
    lo=min(x[0] for x in blocks)
    hi=max(x[1] for x in blocks)
    return dict(low=lo,end=hi,span=hi-lo,transfer=(nx*xa+xb)*(ny*(ya+1)+yb+1))

def compare(report):
    records=[]
    for key,detail in report['details'].items():
        ch=int(key)
        source=ch in (25,28)
        pair={25:(25,18),18:(25,18),28:(28,22),22:(28,22),21:(28,21)}[ch]
        channel='read_dims' if source else 'write_dims'
        flags='rflags' if source else 'wflags'
        matches=[]
        tick=detail['tick']
        for i,row in enumerate(report['rows']):
            if not (pair==(row['read'],row['write']) and row['rd'] and row['wr']
                    and row['first_tick']<=tick<=row['last_tick'] and row[flags]==detail['flags']):continue
            s=row['shadow']
            if pair==(25,18):
                if s[1]!=7 or s[3]!=3:continue
            elif not (s[0]==10 and s[3]==(5 if ch!=21 else 3)
                     and row['read_dims']==[[8,215],[1152,7],[1152,7]]):continue
            matches.append(i)
        item=dict(channel=ch,flags=hex(detail['flags']),tick=tick,possible_rows=matches)
        if len(matches)==1:
            row=report['rows'][matches[0]]
            d=row[channel]
            offsets=[detail['offsets'][k] for k in ('off1b','off2b','off1a','off2a','off3')]
            item.update(shape=d,offsets=offsets,bounds=span(d,offsets))
        records.append(item)
    return records

def test():
    import random
    rng=random.Random(700115)
    for _ in range(5000):
        nx,ny,ya,yb=(rng.randrange(6) for i in range(4))
        xa,xb=(rng.randrange(1,50) for i in range(2))
        ob,pb,oa,pa,last=(rng.randrange(-70,70) for i in range(5))
        pos=n=0
        lo=hi=0
        for j in range(ny+1):
            y=ya if j<ny else yb
            for i in range(nx+1):
                width=xa if i<nx else xb
                for l in range(y+1):
                    lo=min(lo,pos)
                    pos+=width
                    n+=width
                    hi=max(hi,pos)
                    if l<y:pos+=oa if i<nx else ob
                pos+=last if i==nx else pa if j<ny else pb
        assert span([(nx,ny),(xb,yb),(xa,ya)],[ob,pb,oa,pa,last])==dict(low=lo,end=hi,span=hi-lo,transfer=n)
    fixtures=json.loads((Path(__file__).resolve().parents[1]/'encode/flags.json').read_text())
    for packets in fixtures.values():
        for v in packets.values():
            offsets=[int(x,16) for x in v['stride_hex']]
            offsets=[x-2**32 if x>=2**31 else x for x in offsets]
            r=span(v['shape'],offsets)
            assert r['span']==r['transfer']==v['bytes'] and r['low']==0
    print('PASS 5000 explicit signed strides, source and output from both controller models')

if __name__=='__main__':test()
