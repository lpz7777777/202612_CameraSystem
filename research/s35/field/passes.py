#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline ARM rear-stage replay plus reports 3222 and 3224. No device API.
Run with local WSL Python, source ~/ml700d-work/env.sh first.
All image addresses are synthetic and unmapped. Output contains no addresses.
"""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'research/s34/encode'),str(ROOT/'tools')]
from field import Half,capacity
from jpeg import BASE, IMAGE, JP, R, SUITE, word
from check_s21_preview import stream,parse,jpeg_frame
assert __debug__
YUV_READY,TOP_DONE=0x80000000,0x80000006
BLOCK=5184*1728*2
OV=word(0x15c8dc)
class Replay(Half):
 def trace(self,u,pc,sz,ctx):
    if pc==BASE+0x15d638:return self.ret(4)
    if pc==BASE+0x15ffe4:return self.ret(1)
    if pc==BASE+0x231ca4:return self.ret(1)
    if pc==BASE+0x34089c:
        self.write(u.reg_read(R+2),0x9b000)
        self.write(0x9b000+12,IMAGE)
        return self.ret()
    if pc==0x1699c:return self.ret()
    if pc==BASE+0x15bc6c:self.rear=u.reg_read(R)-IMAGE
    if any(lo<=pc-BASE<hi for lo,hi in ((0x15cabc,0x15cb1c),(0x15cc28,0x15cd60),
          (0x15bc6c,0x15bec8),(0x35b64c,0x35b72c),(0x35ef64,0x35ef6c))):return
    return super().trace(u,pc,sz,ctx)

def test(order,cap):
    h=Replay().prepare(blocks=(cap,))
    assert h.read(OV+24,2)==(0,0)
    assert h.val(JP+128)==(3456<<16)|5184
    assert h.starts==[(22,0),(21,0),(28,4)]
    h.write(OV+48,SUITE)
    # The front completion notifies a mocked owner. Synthetic delivery to
    # the rear handler follows. No task scheduler, DMA or timing is modeled.
    h.enter(h.cbr[28,0],28,irq=True)
    assert h.actions[-1]=='notify'
    initial=len(h.regs)
    counts=[]
    for event in order:
        h.enter(BASE+0x15cabc,0x9a000,0,event)
        counts.append(len(h.starts)-3)
    assert not counts[0]
    on=len(set(order))==2
    assert counts[-1]==int(on)
    if on:
        assert h.rear==BLOCK and h.read(OV+24,2)==(0,0)
        assert h.starts[3:]==[(28,4)]
        base=h.val(h.edmac+4)+(12<<8)
        addresses=[v for k,v in h.regs if k==base+8]
        assert len(addresses)==2 and addresses[1]-addresses[0]==BLOCK
        assert [(k-base,v) for k,v in h.regs[initial:] if base<=k<base+256]==[
            (4,0x20040000),(8,addresses[1]),(4,0x20040000),(0,1)]
        assert (h.val(JP+128)&65535,h.val(JP+128)>>16)==(5184,3456)
    else: assert len(h.regs)==initial
    return counts

def read(p):return json.loads(p.read_text(encoding='utf8'))
def field(name,n):
    d=ROOT/'private/studio-link/samples'/name
    p,g=read(d/'pixels.json'),read(d/'digic.json')
    task=read(d/'task.json')['task']
    assert p['file']==n and task['photo']==f'IMG_{n}.JPG'
    assert p['seq']==g['header']['seq'] and not p['fail'] and p['mask']==[255]*3
    assert p['yuv'][:64]==p['yuv'][64:128]
    valid=[r for r in g['rows'] if r['rd'] and r['wr']]
    enc=sorted((r for r in valid if r['read']==28 and r['write']==22),key=lambda r:r['first_tick'])
    dcf,=[r for r in enc if capacity(r['read_dims'])==174960]
    assert dcf['samples']==2 and capacity(dcf['write_dims'])==65536
    large=[r for r in enc if capacity(r['read_dims'])==BLOCK]
    assert large[0]['last_tick']<dcf['first_tick']<large[1]['first_tick']<=large[-1]['last_tick']<dcf['last_tick']
    assert all(r['rflags']==0x20040000 for r in large)
    assert [r['first_tick'] for r in large[:2]]==p['tick'][:2]
    assert all(r['wflags']&0x60001000==0x20000000 for r in g['rows'] if r['wr'] and r['write']==20)
    dec=sorted((r for r in valid if r['read']==25 and r['write']==18 and capacity(r['write_dims'])==5038848),key=lambda r:r['first_tick'])
    a,b,readback=[capacity(r['write_dims']) for r in large[:1]],[capacity(r['write_dims']) for r in large[1:]],[capacity(r['read_dims']) for r in dec]
    assert len(b)==len(readback) and b[:-1]==readback[:-1] and b[-1]>readback[-1]
    assert sum(readback)==2015232 and sum(b)<task['rd']<a[0]
    assert dec[0]['first_tick']>dcf['last_tick']
    h=g['header']
    return dict(frame=n,source=name,unstable=h['unstable'],dropped=h['drops'],raw_word_repeats=64,
        first_ticks=p['tick'][:2],active_samples=[large[0]['samples'],sum(r['samples'] for r in large[1:])],
        first_W22=a,second_W22=b,next_R25=readback,full_JPG_in=task['rd'],
        DCF_ticks=[dcf['first_tick'],dcf['last_tick']],D5_bytes_per_beat_R28_W20=2,
        prefix_matches=len(b)-1,w22_and_r25_physical_identity_proven=False)

def main():
    src=ROOT/'private/organization/s31-tests/pre3200/IMG_3200.CR2'
    raw=src.read_bytes()
    jpeg=stream(src.with_suffix('.JPG').read_bytes())
    preview=raw[slice(*parse(raw)[0][0])]
    assert jpeg_frame(jpeg)==jpeg_frame(preview)==((192,5184,3456,8,(33,17,17)),589)
    assert jpeg[2:6]==preview[2:6]==bytes.fromhex('ffdb0084') and jpeg[6:136]!=preview[6:136]
    obs=[field('20261222-234034-177921',3222),field('20261222-234300-124545',3224)]
    labels={'Y':YUV_READY,'T':TOP_DONE}
    trials={pair:test([labels[x] for x in pair],obs[0]['first_W22'][0]) for pair in ['YT','TY','YY','TT']}
    for x in obs:
        for cap in [x['first_W22'][0],x['second_W22'][0]]:
            assert test([TOP_DONE,YUV_READY],cap)==[0,1]
    o=dict(simulation=True,physical_custom_transfer=False,
        controls=dict(Y='synthetic YUV ready',T='synthetic top JPEG done',
          added_starts_after_each=trials,restarted_channel=28,rear_relative_bytes=BLOCK,
          jpeg_width=5184,jpeg_height=3456,caller_image_base_mocked=True,
          original_output_and_aux_restarted=False,port_geometry_rewritten=False),
        reference_3200=dict(jpeg_without_app=len(jpeg),embedded=len(preview),
             distinct_quantization=True,equal_dimensions=True),
        samples=obs,interpretation='Two main passes are favored. Each starts with the same upper pixels. A lower handoff inside each pass is modeled, not observed. W22 and R25 values are buffer capacities, not JPEG lengths.')
    Path(__file__).with_suffix('.json').write_text(json.dumps(o,indent=2)+'\n')
    print('PASS rear-stage event order and duplicate controls, four observed initial capacities, 3200 reference, 3222 + 3224')
if __name__=='__main__':main()
