"""One fixed Canon resize on the S37.1 test photo. No camera writes, no shutter, no command retries."""
import sys,io,time,hashlib,json,argparse
from pathlib import Path
from PIL import Image
from capabilities import opened,supported,root
from transport import _wire as wire, _wpd as wpd
import link_client as link,remote,review,digic,sample36
from link_client import guard
base=root/'private/organization'
source=base/'s37a-tests/post3244/IMG_3244.JPG'
digest='b6e8336295bd66e30c54bf2d60921caf186353416a65934b3762d1d4d4852349'
handle=0x9190cac2 # Observed WPD JPEG object on 100CANON. No raw or arbitrary handles.
modes={'small':(640,480,2097152),'large':(1632,1088,4194304)}
def ms(start):return round(1000*(time.monotonic()-start),3)
def save(p,data):p.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
def block(send,offset,n,total):
    guard(0<=offset and 0<n<=wire.MAX_BLOCK and offset+n<=total<=4194304,'Invalid range')
    result=send(13,{wire.OP:0x912e,wire.ARGS:[handle,offset,n]})
    cookie=result.get(wire.COOKIE)
    guard(cookie,'No data channel, response '+str(result.get(wire.CODE)))
    try:
        chunk=min(result.get(wire.OPTIMAL) or n,n)
        guard(chunk>0 and result.get(wire.TOTAL)==n,'Unexpected data size '+str(result.get(wire.TOTAL)))
        data=wire._receive(send,cookie,n,chunk)
    finally:
        end=send(wire.END,{wire.COOKIE:cookie})
    guard(end.get(wire.CODE)==0x2001 and len(data)==n,'Incomplete transfer')
    return data

def render(send,mode,record):
    w,h,capacity=modes[mode]
    start=time.monotonic()
    reply=send(12,{wire.OP:0x912d,wire.ARGS:[handle,w,h,capacity]})
    record.update(submit_ms=ms(start),reply=reply)
    guard(reply.get(wire.CODE)==0x2001,'No completed job. Do not retry. '+str(reply))
    try:
        t=time.monotonic()
        params=reply.get(wire.PARAMS,[])
        guard(len(params)==3 and params[:2]==[w,h] and 128<=params[2]<capacity,'Invalid geometry or length '+str(reply))
        n=params[2]
        data=bytearray()
        while len(data)<n:
            data.extend(block(send,len(data),min(n-len(data),wire.MAX_BLOCK),n))
            guard(data[:2]==b'\xff\xd8','Missing SOI')
        record['transfer_ms']=ms(t)
    finally:
        t=time.monotonic()
        release=send(12,{wire.OP:0x912f,wire.ARGS:[handle]})
        record.update(release=release,release_ms=ms(t),roundtrip_ms=ms(start))
        guard(release.get(wire.CODE)==0x2001,'Release uncertain. Stop.')
    guard(data[-2:]==b'\xff\xd9','Missing final EOI')
    with Image.open(io.BytesIO(data)) as im:
        guard(im.format=='JPEG' and im.size==(w,h) and im.mode=='RGB','Unexpected JPEG')
        im.load()
        record.update(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),pixel_sha256=hashlib.sha256(im.tobytes()).hexdigest())
    return bytes(data)

def test(mode,trace=True):
    guard(hashlib.sha256(source.read_bytes()).hexdigest()==digest,'Local source does not match')
    p=base/'s38-tests/resize'/time.strftime('%y%m%d-%H%M%S-{}'.format(mode))
    p.mkdir(parents=True)
    print(p,flush=True)
    record=dict(mode=mode,trace=trace,source=digest)
    with opened() as dev:
        guard({0x912d,0x912e,0x912f}<=supported(dev),'Missing native operations')
        def send(cmd,fields):return wpd._send(dev,cmd,fields)
        class Adapter:
            def exchange(self,args,phase,data):return wire.transfer(send,args,phase,data)
        session=link.Session(Adapter())
        s=session.status()
        guard(s['build']=='S37.1' and s['file']==3244 and s['lab']==3 and s['small']>=20480
              and review.can_capture(dict(s,authorized=bool(s['token']))) and session.info(1019) is None,
              'Need idle S37.1, Test+, 3244, battery >=2, free heap >=20KiB')
        record['before']=link.public_result({'status':s})['status']
        if trace:
            seq=remote.handoff(session,s,True)
            time.sleep(.18)
        try:
            if mode!='idle':
                data=render(send,mode,record)
                (p/'result.jpg').write_bytes(data)
        finally:
            save(p/'report.json',record)
            print({k:v for k,v in record.items() if k!='before'},flush=True)
        if trace:time.sleep(max(0,seq[3]+6.5-time.monotonic()))
        else:time.sleep(.5)
        b=session.status()
        record['after']=link.public_result({'status':b})['status']
        save(p/'report.json',record)
        guard(b['token']==s['token'] and b['build']==s['build'] and b['uptime_ms']>=s['uptime_ms']
              and b['file']==s['file'] and not (b['busy'] or b['error'] or b['queued'] or b['io'] or b['playback']),'Camera changed')
        print('small',s['small'],b['small'],'battery',b['battery'])
        if trace:
            guard((b['token'],b['lab_seq'],b['file'])==seq[:3],'Invalid observation window')
            d=digic.read(session,seq[1],s['build'])
            save(p/'digic.json',d)
            print(d['header'])
            edge=sample36.read(session,d['header'],s['build'])
            save(p/'edges.json',edge)
            print(edge['summary'])
    return p
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('mode',choices=['idle',*modes])
    a.add_argument('--no-trace',action='store_true')
    opt=a.parse_args()
    test(opt.mode,not opt.no_trace)
