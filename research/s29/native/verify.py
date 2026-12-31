#!/usr/bin/env python3
"""Recheck local, filtered guest traces in combination with the 3172 originals."""
import json,hashlib,re,struct
from pathlib import Path
from flow import ROOT,checked_rom

LOG=ROOT/'private/organization/s29-tests/native'
CARD=ROOT/'private/organization/s28-field/card'
ALBUM=CARD/'DCIM/100CANON'
J='IMG_3172.JPG'
R='IMG_3172.CR2'

def main():
    if not __debug__:raise SystemExit('Enable checks (remove -O).')
    checked_rom()
    auto=hashlib.sha256((ROOT/'build/700D.115-s28/autoexec.bin').read_bytes()).hexdigest()
    photo=(ALBUM/J).read_bytes()
    base=(CARD/'ML/FILM/BACKUP/100CANON'/J).read_bytes()
    raw=(ALBUM/R).read_bytes()
    off,=struct.unpack_from('<I',raw,98)
    size,=struct.unpack_from('<I',raw,122)
    preview=raw[off:off+size]
    assert base!=photo and len(preview)==size and photo.endswith(preview[2:])
    inputs={'base':base,'jpeg':photo,'pair':preview}
    expected=['Driver.DecodeA','Dec.SelectChannels','Dec.Request','Dec.LockCandidate',
              'Dec.Wait','Dec.JP51Setup','JP51 ImgPlayDr mode 0x10008',
              'JP51 ImgPlayDr control 0x80000000','Dec.ConnectRead5',
              'CHSW ImgPlayDr RAM -> RD#25 -> <5>','Dec.PackStart']
    traces={}
    for b in ['stock','s28']:
        for c in ['empty','base','jpeg','pair']:
            data=json.loads((LOG/f'{b}-{c}.json').read_text())
            assert [data['build'],data['case']]==[b,c] and data['mode']==[0,1]
            assert data['autoexec']==(None if b=='stock' else auto)
            assert data['early']==['Init.Decode','Init.Encode']
            assert data['idle']==dict(reads={},trace=[])
            reads=data['play']['reads']
            points=data['play']['trace']
            assert points.count('GUI_SWITCH')==1
            # ShootBlac also performs JP51 writes in a stock boot with no files.
            filtered=[x for x in points if not x.startswith('JP51 ShootBlac ')]
            if b=='stock':traces[c]=filtered
            else:assert filtered==traces[c]
            if c=='empty':
                assert filtered==['GUI_SWITCH'] and not reads
                print('PASS',b,c,'no card photo reads or decode; JP51 hits',len(points)-1)
                continue
            src=inputs[c]
            assert src[:2]==b'\xff\xd8' and src[-2:]==b'\xff\xd9'
            target='IFD0' if c=='pair' else J
            assert reads[target]['unique']==data['file_lengths'][target]==len(src)
            assert set(reads)==({'IFD0',R} if c=='pair' else {J})
            assert filtered[1:3]==['CHSW ImgPlayDr RAM -> RD#25 -> <6>','CHSW ImgPlayDr <6> -> WR#18 -> RAM']
            assert all(x.startswith('EDMAC ') and '<6>' in x for x in filtered[3:6])
            assert filtered[6:-1]==expected
            t=re.fullmatch(r'EDMAC R25 <5> (\d+)x(\d+)',filtered[-1])
            assert t
            volume=int(t[1])*int(t[2])
            # Geometry as logged by the model only. Never conflate the volume
            # with the number of bytes actually consumed by the unmodelled core.
            print('PASS',b,c,'media',target,'exact SD range',len(src),
                  'model read geometry',t[1]+'x'+t[2],'product',volume)
    print('PASS 8 PLAY controls, 6 positive first-stage sequences, 0 DivRead/Update/Resume/encoder hits.')
    for case,begin in [('resize',7),('filters',6)]:
        data=json.loads((LOG/f'stock-{case}.json').read_text())
        assert data['mode']==[0,2] and data['autoexec'] is None
        assert data['play']['reads'][J]['unique']==len(photo)
        points=[x for x in data['play']['trace'] if x!='GUI_SWITCH' and not x.startswith('JP51 ShootBlac ')]
        assert points==traces['jpeg'][1:]
        images=[next(LOG.glob(f'{case}-{n:02d}-*.png')).read_bytes() for n in range(begin,begin+4)]
        assert all(x==images[0] for x in images[1:])
        print('PASS',case,'8 seconds, JPEG input only, three unchanged frames, no observed encoding')
    print('QEMU proves control flow and SD source only. No JPEG pixels, cycle counts or scale acceptance inferred.')

if __name__=='__main__':main()
