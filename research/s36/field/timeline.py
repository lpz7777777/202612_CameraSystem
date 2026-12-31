"""Evaluate actual sample edges without interpreting a gap as an idle channel."""
from pathlib import Path
import json
root=Path(__file__).resolve().parents[3]
here=root/'private/organization'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def windows(e,labels):
    starts=[]
    for i,r in enumerate(e['events']):
        if not set(r['names']).intersection(labels):continue
        a=r['tick']
        b=e['events'][i+1]['tick']-1 if i+1<len(e['events']) else e['ticks']
        if starts and starts[-1][1]+1==a:starts[-1][1]=b
        else:starts.append([a,b])
    return starts
def measure(row):
    folder=root/'private/studio-link/samples'/row['source']
    e=read(folder/'edges.json')
    h=read(folder/'digic.json')['header']
    t=read(folder/'task.json')['task']
    assert (e['seq'],e['ticks'],e['reason'])==(h['seq'],5000,1)
    assert not e['summary']['drops'] and not e.get('counter_drops',0)
    channels=('R28','W22','W21','R25','W18')
    for bit,label in zip(channels,['rd28','wr22','wr21','rd25','wr18']):
        assert e['sampled_ticks'][bit]==h[label]
    labels=['encode_cb','decode_cb','jp_irq','jp_defaults','w22_callback','w22_renew','w22_pop_renew',
            'decoder_started','w18_callback','w22_control','w22_request','warm_defaults','unknown_encoder_pair',
            'R28','W22','W21','R25','W18','gated']
    groups={k:windows(e,[k]) for k in labels if k in e['sampled_ticks']}
    def observed(tick):
        if not 1<=tick<=e['ticks']:return None
        return next(set(x['names']) for x in reversed(e['events']) if x['tick']<=tick)
    checks={}
    if 'warm_defaults' in e['sampled_ticks']:
        disagreement=[s['tick'] for s in e['events'] if ('jp_irq' in s['names']) !=
                      bool({'encode_cb','decode_cb'}.intersection(s['names']))]
        checks['irq_disagreements']=disagreement
        checks['default_with_w22_callback']=[t for t in range(1,e['ticks']+1)
            if {'jp_defaults','w22_callback'}<=observed(t)]
        checks['default_with_w22_dma']=[t for t in range(1,e['ticks']+1)
            if {'jp_defaults','W22'}<=observed(t)]
    results=[]
    for i,(tick,n) in enumerate(e.get('counters',[])):
        following=observed(tick)
        start=tick
        while start>1 and 'encode_cb' in observed(start-1):start-=1
        results.append(dict(tick=tick,value=n,callback_lead_ticks=tick-start,
              at_count=sorted(following.intersection(['W22','W21','encode_cb','w22_control','jp_irq','gated'])),
              two_ticks_later=sorted((observed(tick+2) or set()).intersection(['W22','W21','encode_cb','w22_control','jp_irq','gated']))))
    if len(results)==5: print('JPEG input minus second retained count', t['rd']-results[1]['value'])
    print(row['photo'],'change',e['summary']['change'],'encode',groups['encode_cb'],'decode',groups['decode_cb'],'counts',e.get('counters',[]))
    return dict(name=row['photo'],period_us=h['period'],mean_us=h['total_us']/5000,peak_us=h['peak_us'],
                checks=checks,callbacks=groups,retained=results,jpeg_input=t['rd'],jpeg_output=t['wr'],
                edge_count=len(e['events']),boot_default=sorted(observed(1)),last=sorted(observed(5000)),
                proof_of_irqs_drained=False)
if __name__=='__main__':
    for tag in ['s36','s36a']:
        folder=here/(tag+'-tests')
        if not (folder/'results.json').exists():continue
        output=[measure(row) for row in read(folder/'results.json') if 'analysis' in row]
        (folder/'timeline.json').write_text(json.dumps(output,indent=2)+'\n',encoding='utf-8')
