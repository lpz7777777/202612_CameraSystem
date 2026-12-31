#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S38 offline validation. Results only in the local test folder."""
from pathlib import Path
import json
import sys
from link_test import Linked,BUILD
from roundtrip import Roundtrip
from direct import Direct,vector
from split import Split
from caps import check as limits

def direct():
    truth,jpeg=vector()
    cases=['normal','busy','busy_abort','busy_release','busy_abort_release',
           'missing_write','missing_write_abort','missing_write_drain',
           'missing_write_abort_drain','missing_read','missing_read_drain',
           'missing_jp','timeout','timeout_drain','cancel_pixels',
           'cancel_pixels_drain','cancel_header','cancel_header_drain',
           'early','header_timeout','late','late_header']
    for case in cases:
        row=Direct().run(jpeg,truth,case)
        assert row['valid']==(case in ['normal','busy_release','missing_read',
                'missing_read_drain','missing_jp','late','late_header'])
        assert row['blocked']==(case in ['busy','busy_abort','missing_write',
                'missing_write_abort','missing_read','timeout','cancel_pixels','cancel_header','early'])
        assert row['stale_event']==int(case.startswith('late'))
        assert (row['code']==0)==(case in ['normal','busy_release','busy_abort_release',
                'cancel_header_drain','late','late_header'])
        if case=='header_timeout':assert row['assertion']==[1119,'0xff2c37e0']
        else:assert row['assertion'] is None
        assert (row['play']==13)==(row['held']==29)
        assert bool(row['failure'])==(case=='early')
        yield row

def split():
    truth,jpeg=vector()
    for case in ['normal','busy','early','cancel_header','cancel_pixels','cancel_both',
                 'cancel_header_lost','cancel_pixels_lost']:
        row=Split().run(jpeg,truth,case)
        assert not row['waits'] and not row['assertion']
        assert row['valid']==(case=='normal')
        assert row['blocked']==case.endswith('lost')
        assert bool(row['irqs'])==row['blocked']
        assert row['code']==(None if row['blocked'] else 13 if case=='busy' else 0 if case=='normal' else 1)
        yield row

def trip():
    for width,height in [(160,120),(640,480),(1632,1088),(5184,3456)]:
        cases=['normal','decode','encode']
        if width==160:
            cases+=['paused','busy','encoder_busy','missing_write','lost_input','lost_output','lost_jp']
        for case in cases:
            row=Roundtrip().run(case,width,height)
            assert row['stuck']==(case in ['busy','encoder_busy','missing_write'])
            if case=='paused':
                assert row['callback']==[0,0] and not row['dma']
            if not row['stuck'] and case!='paused':
                assert len(row['coverage'])==(1 if case in ('decode','encode') else 2)
                assert all(x['bytes']==width*height*2 for x in row['coverage'])
                assert row['callback'][-1]==(9 if case in ('lost_output','lost_jp') else 0)
                assert row['busy']==0
            yield row

def linked():
    for case,status in [('normal',0),('paused',1),('race',15),('token',1),('active',1),
                        ('encode_race',35),('busy',13),('missing_write',13),('lost_input',0),
                        ('lost_output',34),('guard',16),('color',17),('eoi',38)]:
        row=Linked().run(case)
        fields=row['fields']
        assert fields[3]==status,(case,fields)
        assert row['waiting']==(status==13)
        assert row['reaps']==len(row['returns'])
        if status==0:
            assert fields[2]==6 and fields[13:18]==(2,1809,1,0,0)
            assert fields[20:]==(0,65496,65497,2)
            assert row['requests']==[1,7]
            assert row['graded_sha256']=='aeed1b1ebeaef0337205838922dd3018d5a363ca784a4ad74f2d83538cc75b49'
            assert [v[-1] for v in row['dma']]==[16384,38400,262144,38400]
        yield row

def main():
    assert __debug__
    count=0
    for name,fn in [('trials',linked),('roundtrip',trip),('direct',direct),('split',split)]:
        rows=list(fn())
        text=''.join(json.dumps(row)+'\n' for row in rows)
        (BUILD/(name+'.jsonl')).write_text(text)
        print('PASS',name,len(rows),flush=True)
        count+=len(rows)
    budget=limits()
    (BUILD/'caps.json').write_text(json.dumps(budget,indent=2)+'\n')
    print('PASS',count,'ARM scenarios and',len(budget['resize']),'local resize JPEG headers')

if __name__=='__main__':
    main()
