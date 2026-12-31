#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded supervisor model. Quarantined instances are stopped by the host.
Never schedule any physical work. A timeout does not authorize buffer reuse.
"""
import json
from engine import Engine,CASES,Hold,BASE,JP,F
from safety import snapshot

class Withdraw(Engine):
    # Staged substitute for a real timer, channel status reader,
    # cache synchronizer and interrupt fence. No wall-clock assumption.
    def withdraw(self,alarm,initial,events,ack=True,flush=True):
        self.alarm=alarm
        self.initial=initial
        self.events=events
        self.synced=flush
        self.jp_idle=ack
        self.stop_sum=[]
        return self.run35(case='timeout')
    def stopped(self):
        return super().stopped() and self.jp_idle and self.synced
    def event(self):
        self.n=self.count
        assert self.limit_wait==30000 and self.deadlines==[40]
        # Independent expiration of a supervisor's operation budget,
        # regardless of whether the original worker was notified.
        for token in self.initial:
            if token=='R':self.complete(28,1)
            elif token=='W':self.complete(22,1)
            elif token=='J':self.signal('JP')
            else:raise ValueError(token)
        self.timeout=True
        self.cancelled=True
        self.signal('cancel')
        self.abort_order=[name for name in self.actions if name.startswith('abort')]
        assert self.abort_order=={'':['abort28','abort22'],'R':['abort22'],
                                  'W':['abort28'],'RJ':['abort22'],'RW':[]}[self.initial]
        # At most four observations. Interrupts at larger delays explicitly
        # cannot repair this record and do not authorize a second request.
        for tick in range(1,5):
            for ch,status in self.events.get(tick,()):
                self.complete(ch,status)
            self.idles=(self.idles[-1],tick>=self.alarm)
            self.fence=tick>=self.alarm+1
            self.stop_sum.append(dict(t=tick,drained=self.stopped()))
            if self.stopped():break
        return 9

def run():
    h=Withdraw()
    tests={}
    r,w=(28,0),(22,0)
    early,full=(28,1),(22,1)
    both={1:[r,w]}
    for key,kwargs in (
        ('no_reply',(1,'',{})),('on_time',(1,'',both)),
        ('reverse',(1,'',{1:[w,r]})),('boundary',(3,'',{4:[r,w]})),
        ('after_boundary',(3,'',{5:[r,w]})),('lost_read',(1,'',{1:[w]})),
        ('lost_write',(1,'',{1:[r]})),('active',(5,'',both)),
        ('single_status',(4,'',both)),('clear_retry',(3,'',{1:[early,full],2:[r,w]})),
        ('read_done',(2,'R',{1:[w]})),('write_done',(2,'W',{1:[r]})),
        ('jp_done',(2,'RJ',{1:[w]})),('both_done',(2,'RW',{})),
        ('core_active',(1,'',both,False)),('cache_unknown',(1,'',both,True,False))):
        h.withdraw(*kwargs)
        seen=tests[key]=snapshot(h)
        seen.update(abort=h.abort_order,observations=len(h.stop_sum))
        assert not seen['control_accepted'] and 1<=len(h.stop_sum)<=4
        assert seen['held']==(key in ('no_reply','after_boundary','lost_read',
            'lost_write','active','single_status','core_active','cache_unknown')),key
        if not seen['held']:
            assert h.val(h.handle+4)==3 and h.actions[-1]=='unlock'
            assert h.stop_sum[-1]['drained']
    return dict(offline=True,timer_and_status_injected=True,device_enabled=False,withdraw=tests)
if __name__=='__main__':print(json.dumps(run(),indent=2))
