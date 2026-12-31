#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""JP reset fault injection. Only a model can stop arbitrary guest instructions."""
import json
from engine import Engine,BASE,JP,F,R,Hold
class Reset(Engine):
    def check(self,stage,delay,accept):
        self.polls=[]
        self.stage=stage
        self.delay=delay
        self.accept=accept
        self.replies=[]
        self.unsafe_start=False
        return self.run35()
    def trace(self,u,pc,sz,data):
        if pc==BASE+0x2c30b4:
            self.polls.append(0)
        if pc==BASE+0x2c30cc:
            self.polls[-1]+=1
            if self.stage==len(self.polls) and self.polls[-1]<=self.delay:
                assert self.val(JP)==0x80000000
                return
        if pc in (BASE+0x2c3120,BASE+0x2c3130):
            code=u.reg_read(R)
            if pc==BASE+0x2c3130 or code==0:
                self.replies.append(code)
                if not self.accept and code:
                    raise Hold('reset not acknowledged')
        if pc==0x11798 and any(self.replies):
            self.unsafe_start=True
            raise Hold('reached StartEDmac despite failed reset')
        return super().trace(u,pc,sz,data)

def run():
    rows=[]
    h=Reset()
    for stage in (1,2):
        for delay,accept in ((0,False),(9,False),(10,False),(10,True)):
            h.check(stage,delay,accept)
            rows.append(dict(stage=stage,delay=delay,observe_only=accept,polls=h.polls,
                         replies=h.replies,reached_start_on_failure=h.unsafe_start,
                         retained=bool(h.held),control_accepted=h.accepted()))
            assert max(h.polls)<=10
            assert h.polls[stage-1]==min(delay+1,10) and h.replies[stage-1]==(29 if delay==10 else 0)
            if delay==10:
                assert h.starts==([] if stage==1 else [(22,0)])
                assert h.unsafe_start==accept and h.held and h.val(h.handle+4)==2
                assert h.val(F.ENC+4)==0
                rows[-1]['active_channels']=[ch for ch,arg in h.starts]
                h.signal('cancel')
                rows[-1]['native_cancel_abort']=[a for a in h.actions if a.startswith('abort')]
                assert h.val(F.ENC)==1 and not rows[-1]['native_cancel_abort']
            else:assert h.accepted()
    return dict(physical=False,reset=rows)
if __name__=='__main__':print(json.dumps(run(),indent=2))
