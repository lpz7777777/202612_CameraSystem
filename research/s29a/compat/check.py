#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reconstruct every fixture independently and verify recorded observations."""
from cases import *
import argparse,itertools,re,zlib
from collections import Counter
DECODE=['Driver.DecodeA','Dec.SelectChannels','Dec.Request','Dec.LockCandidate','Dec.Wait',
        'Dec.JP51Setup','Dec.ConnectRead5','Dec.PackStart']
CLOSE=['Dec.Abort','Dec.Cancel','Dec.Unlock']
BUILDS=('stock','s28','s29','s29a')
BASE=ORG/'s29-tests/native'

def frame(path):
    blob=path.read_bytes()
    need(blob.startswith(b'\x89PNG\r\n\x1a\n'),'not PNG')
    i=8
    stream=bytearray()
    while i<len(blob):
        n=int.from_bytes(blob[i:i+4],'big')
        if blob[i+4:i+8]==b'IDAT':stream.extend(blob[i+8:i+8+n])
        i+=12+n
    raw=zlib.decompress(stream)
    need(len(raw)==480*2161 and not any(raw[::2161]),'expected run.save_png image')
    return b''.join(raw[i+1:i+2161] for i in range(0,len(raw),2161))

def verify(d,inputs,release=None):
    r=json.loads((d/'result.json').read_text())
    v=r['build']
    stock=v=='stock'
    watch=v in ('s29','s29a')
    pair=r['paired']
    action=r['action']
    variant=r['variant']
    ident='-'.join((v,variant,'pair' if pair else 'jpg',action))
    need(d.name==ident,'case identity')
    j,raw=inputs[variant]
    expected={NAME+'.JPG':sha(j)}
    target=NAME+'.JPG'
    n=len(j)
    if pair:
        expected[NAME+'.CR2']=sha(raw)
        target='IFD0'
        n=u32(raw,122)
    need(r['verified']==expected,'input digest')
    need(r['standby_mode']==0 and r['autoexec_started']!=stock and
        r['observer_enabled']==watch,'boot selection')
    release=release or ROOT/f'build/700D.115-{v}'
    if not stock:
        need(sha((release/'autoexec.bin').read_bytes())==r['autoexec'],'different release')
    if watch:
        mod=(release/'ML/modules/jpwatch.mo').read_bytes()
        need(sha(mod)==r['jpwatch'] and r['startup']['reads']['jpwatch.mo']['unique']==len(mod),'module control')
    need(set(r['startup']['points'])>={'Init.Decode','Init.Encode'},'coverage control')
    need(not r['idle']['reads'] and not r['idle']['points'],'idle file reads')
    need(set(r['initial_files'])<=set(r['final_files']) and
        set(r['final_files'])-set(r['initial_files'])<={'::/DCIM/EOSMISC/','::/DCIM/EOSMISC/M2100.CTG'},'DCIM change')
    active=r['activity']
    need(active['reads'][target]['unique']==n==r['lengths'][target],'partial read')
    if pair: need(NAME+'.JPG' not in active['reads'],'unexpected paired JPEG read')
    need(active['points']==DECODE and active['jpeg_mode']==['0x10008'],'decoder control changed')
    need(r['shutdown']['points']==CLOSE,'shutdown control changed')
    need(not any(r[k]['assertion'] for k in ('startup','idle','activity','shutdown')),'signature issue')
    rgb=frame(d/'final.png')
    need(sha(rgb)==r['last_frame'],'saved frame mismatch')
    if action=='resize':
        need(r['final_mode']==2 and not r['menu']['reads'],'menu control')
        reference=frame(BASE/'resize-07-down.png')
        need(rgb==reference==frame(d/'selected.png') and sha(rgb)==r['selected'],'unexpected editor progression')
        need(sha(frame(d/'after.png'))==r['after_set'],'intermediate frame')
    else:
        need(r['final_mode']==1 and not any(rgb[:450*2160]),'PLAY framebuffer changed')
    return dict(case=ident,source=target,bytes=n,boot=v,observer=watch,action=action,
                evidence=d.relative_to(OUT).as_posix(),autoexec=r['autoexec'],jpwatch=r['jpwatch'],
                decoder=active['points'][-1],frame=r['last_frame'])

def check(tags,builds,destination=None,release=None):
    source=inputs()
    observations={}
    for label in tags:
        need(re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9-]{0,48}',label),'label')
        path=OUT/label
        manifest=json.loads((path/'manifest.json').read_text())
        for k,(j,r) in source.items():
            for ext,buf in [('JPG',j),('CR2',r)]:
                need(manifest['inputs'][f'{k}/{NAME}.{ext}']=={'sha256':sha(buf),'bytes':len(buf)},'manifest')
        for key in manifest['cases']:
            if key.split('-')[0] in builds:
                need(re.fullmatch('[a-zA-Z0-9-]+',key),'case ID')
                observations[key]=path/key
    req={'-'.join(k) for k in itertools.product(builds,('base','studio','compact'),('jpg','pair'),('play','resize'))}
    need(set(observations)==req,'incomplete case list')
    rows=[]
    for key,d in sorted(observations.items()):
        try: rows.append(verify(d,source,release))
        except Exception:print('Failed check',key,d);raise
    print('PASS',len(rows),'complete cold-boot observations, exact source readback and expected stage boundaries')
    print('sources',dict(Counter(x['source'] for x in rows)))
    print('actions',dict(Counter(x['action'] for x in rows)))
    print('Observed PackStart only. No JPEG completion, M selection or save was verified.')
    if destination:
        destination.write_text(json.dumps(rows,indent=2)+'\n')
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs',nargs='+',help='from oldest to latest, explicit retests override earlier data')
    p.add_argument('--build',nargs='+',choices=BUILDS,default=BUILDS)
    opt=p.parse_args()
    check(opt.runs,opt.build)
