#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated controller regression. No device transport or real JP/EDMAC I/O."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'s34/decode'))
from thumb import *
from vector import reference,sha256

class GuardProbe:
    def arm(self,case):
        self.case35=case
        self.wakes=[]
        self.fired=[]
        self.resets=[]
        self.drains=[]
        self.drain_call=None
        self.failed_reset=False
        self.spins=0
        self.release_result=[]
        self.history=[]
        self.late=None
        self.holdoff=False
        self.preflight=False
        self.stop35=None
    def trace(self,u,pc,sz,data):
        lr=u.reg_read(LR)
        a=u.reg_read(R)
        if pc==0x62d8:
            self.wakes.append([hex(lr),u.reg_read(R+1),self.sem.get(a)])
            if lr in (0xff4007f8,0xff4008bc):
                self.drain_call=READ if lr==0xff4007f8 else WRITE
                self.drains.append((self.drain_call,self.sem[a]))
        if pc==0xff2c30b4:
            self.resets.append(hex(lr))
            self.failed_reset=(self.case35=='stuck_reset' and lr==0xff40080c)
        if pc==0xff2c30cc and self.failed_reset:
            self.spins+=1
            assert self.val(JP)==0x80000000
            return # No JP acknowledgement. Let the original polling loop run.
        if pc==0xff40080c:
            self.release_result.append(a)
        if pc==FREE:
            self.history.append(('unlock',self.read(DEC+4,4)))
        if pc==0xff4009bc:
            raise AssertionError("data executed")
        return super().trace(u,pc,sz,data)
    def event(self):
        # Emulate disabled/timed out wait, a spurious wake or a duplicate
        # delivery without invoking any synthetic W completion.
        if self.waiting and self.waiting==self.val(DEC+104):
            c=self.case35
            ch=self.drain_call
            if c in ('wait_error','cross','duplicate','drop_read','drop_write'):
                sem=self.waiting
                self.waiting=None
                if c=='wait_error':return 9
                if (c=='drop_read' and ch==READ) or (c=='drop_write' and ch==WRITE):
                    raise Blocked
                def issue():
                    self.enter(self.cbr[ch,2],ch if ch==READ else 0,irq=True)
                    self.fired.append(ch)
                if ch==READ:
                    self.late=self.cbr[ch,2]
                    issue()
                    if c=='duplicate':issue()
                elif c=='cross':
                    assert self.late
                    self.enter(self.late,READ,irq=True)
                    self.fired.append(READ)
                else:
                    issue()
                if not self.sem[sem]:raise Blocked
                self.sem[sem]-=1
                return 0
        if self.phase_waiting():
            if len(self.deadlines)==1 and self.case35 in ('cross','duplicate','drop_read','drop_write','wait_error'):
                self.phase=None
                self.header(0x21)
                if isinstance(self,Thumb):
                    sem=self.val(STATE+4)
                    assert self.sem[sem]==1
                    self.sem[sem]-=1
                return 0
            if len(self.deadlines)==2:
                self.previous_cb=self.cbr[WRITE,0]
                self.previous_arg=self.args[WRITE,0]
                if self.case35 in ('cross','duplicate','drop_read','drop_write','wait_error'):
                    return 9
                if self.case35=='late_write':
                    assert self.captured==(self.previous_cb,self.previous_arg)
                    self.enter(*self.captured,irq=True)
                    self.write(JP+0x44,0x400)
                    self.enter(self.irq,irq=True)
                    assert self.sem[self.val(STATE+4)]==1
                    self.sem[self.val(STATE+4)]-=1
                    return 0
        return super().event()
    def phase_waiting(self):
        return (bool(self.phase) if isinstance(self,Thumb) else not self.waiting)
    def run(self,case):
        self.arm(case)
        fault=case if case in ('busy','cancel_pixels','header_timeout') else 'normal'
        self.scenario(fault,15073 if isinstance(self,Thumb) else 11244,drain=True)
        return self
    def result(self):
        return dict(code=self.code,blocked=self.block,started=[r[0] for r in self.seen],
                    cleanup_waits=self.drains,drain_notifications=self.fired,
                    reset_code=self.release_result,reset_spins=self.spins,
                    handle=self.val(self.handle+4),armed=len(self.cbr),
                    cleanup_flags=[list(v[:2]) for k,v in self.history if k=='unlock'],
                    waits=self.wakes)
class Small(GuardProbe,Thumb):
    def again(self,case):
        """Reuse the existing guest, service singleton, RTOS state and stack."""
        self.captured=self.previous_cb,self.previous_arg
        assert self.code==0 and self.val(STATE) and not self.busy34()
        self.arm(case)
        self.code=None
        self.seen=[]
        self.routes=[]
        self.deadlines=[]
        self.phase=None
        self.sem_before=self.sem.copy()
        self.write(0xf0000,self.length,0,OUTPUT,0)
        self.code=self.call34(CALLER,0,0,1,SUITE)
        return self
class Full(GuardProbe,Bus):pass

if __name__=='__main__':
    for typ in (Small,Full):
        for case in ('normal','stuck_reset','drop_read','drop_write','wait_error','cross','duplicate'):
            print(typ.__name__,case,typ().run(case).result(),flush=True)
    h=Small().run('normal')
    print(h.again('normal').result())
    print(h.again('late_write').result())