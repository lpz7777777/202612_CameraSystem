#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S38.1 tests: real OEM ARM service transitions + ARM/Thumb trial."""
from trial_a import TrialA
from power import Power
import json
import sys

def check_pair():
    cases=['normal','nested','too_early','lost_increment','release_race']
    for case in cases:
        row=Power().run(case)
        if case in ('normal','nested'):
            assert row['history'][-1][1:]==[0,65536,0] and row['shutdowns']==1
        if case=='normal':
            assert row['commands']==[18,1,9,7,9] and row['callback']==[0,0]
        if case=='too_early':assert row['history'][-1][1:]==[0,0,0]
        if case=='lost_increment':assert row['history'][-1][1:]==[1,0,0]
        if case=='release_race':assert row['history'][-1][1:]==[1,65536,0]
        yield row

def check_trial(row):
    failure={
        'normal':0,'slow':0,'wake_timeout':8,'initial_owner':1,'peer_resume':8,
        'peer_decode':15,'peer_encoder':35,'race':15,'encode_race':35,'busy':13,
        'missing_write':13,'lost_input':0,'lost_output':34,'guard':16,'color':17,
        'eoi':38,'token':1,
    }
    case=row['case']
    f=row['fields']
    assert len(f)==32 and f[3]==failure[case] and f[15]==1
    assert f[24]==(0 if case=='initial_owner' else 65536)
    assert f[25]==int(case not in ('initial_owner','token'))
    assert f[26]==row['shutdowns']==int(case in ('normal','slow','lost_input','color','eoi'))
    assert f[28]==row['ref'] and f[27]==row['suspend']
    assert row['reaps']==len(row['returns'])==row['commands'].count(9)
    if f[26]:assert tuple(f[27:30])==(65536,0,0) and f[31]==0
    if case.startswith('peer_'):assert f[28]==2
    if case=='wake_timeout':assert f[30]==1000 and not row['commands']
    if case=='slow':assert f[30]==990
    if not f[3]:
        assert row['commands']==[18,1,9,7,9] and row['returns']==[0,0]
        assert row['graded_sha256']=='aeed1b1ebeaef0337205838922dd3018d5a363ca784a4ad74f2d83538cc75b49'
        assert f[2]==6 and f[20]==0 and f[14]==1809
        assert len(row['events'])==(3 if case=='lost_input' else 4)
    return row

def run():
    cases=['normal','slow','wake_timeout','initial_owner','peer_resume','peer_decode',
           'peer_encoder','race','encode_race','busy','missing_write','lost_input',
           'lost_output','guard','color','eoi','token']
    folder=TrialA.build
    pair=list(check_pair())
    (folder/'power.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in pair))
    rows=[check_trial(TrialA().run(case)) for case in cases]
    (folder/'report.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
    print('PASS',len(pair),'ARM schedules and',len(rows),'ARM/Thumb linked trials')
if __name__=='__main__':
    run()
