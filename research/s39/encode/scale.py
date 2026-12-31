#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated 700D.115 service entry points below ImagePlay. No physical access."""
import json
from selector_test import OUT, BANK
from roundtrip import (Roundtrip, USER, OUTPUT, DEST, JP, JP_IRQ, READ, WRITE,
                       ENC, BASE, R, Blocked, TRY, ENC_IDS)
from fixture import LR

CB = 0xa04a0
GUARD = 0x8643521f


class Service39(Roundtrip):
    def trace(self,u,pc,sz,ctx):
        if pc == CB:
            assert u.reg_read(R)==USER
            self.accept.append(self.read(USER+68,2))
            return self.ret()
        if pc == 0x62d8 and u.reg_read(LR)==BASE+0x2c7160:
            assert self.fault=='blocked' and self.val(self.handle+4)==1
            assert u.reg_read(R+1)==0
            self.stuck=True
            raise Blocked()
        return super().trace(u,pc,sz,ctx)

    def submit(self):
        self.opcode=7
        self.handle=self.encode
        self.accept=[]
        self.calls=[]
        self.w,self.h=5184,8
        for _ in range(self.rounds):
            self.write(USER-4,GUARD)
            self.write(USER,1,OUTPUT,self.w,0,0,self.w,self.h,1,1,8,8,DEST,524288,
                       self.kind,self.scale,0,0,0,0,GUARD)
            self.enter(BASE+0x40721c,CB,USER)
            self.enter(BASE+0x406aa8,USER)
            assert self.read(USER+56,5)==(self.scale,self.w,self.h,0,0)
            if self.fault=='blocked':
                self.other=self.make([0x10007])
                assert self.call34(TRY,self.other)==0
            try:
                self.enter(BASE+0x406d2c)
            except Blocked:
                assert self.stuck and not self.seen and not self.accept
                return
            assert self.val(JP+8)>>24==self.scale
            assert bytes(self.uc.mem_read(JP+512,128))==BANK[self.kind]
            assert self.val(ENC+36)==USER and self.busy34()==sorted(ENC_IDS)
            assert self.seen[-2:]==[(18,0,DEST&~0x40000000,524288),(25,327680,OUTPUT&~0x40000000,82944)]
            self.geometry(READ)
            if self.fault!='missing_input':
                assert self.channel(READ,1)==1
            self.write(JP+0x44,0x200 if self.fault=='error' else 0x400)
            self.write(JP+0x20,3 if self.fault=='error' else 0,0xa0000000|13999)
            self.invoke(JP_IRQ)
            if self.fault!='missing_output':
                assert self.channel(WRITE,1)==1
            if self.fault!='normal':
                if self.fault=='error':
                    assert self.accept==[(0,1)]
                elif self.fault=='missing_output':
                    assert not self.accept and self.read(USER+68,2)==(13999,0)
                else:
                    assert self.fault=='missing_input' and self.accept==[(13999,0)]
                # A stale, failed or partial transaction remains isolated.
                assert self.cbr and self.busy34()==sorted(ENC_IDS)
                return
            assert self.accept.pop()==(13999,0) and not self.accept
            assert [e[:2] for e in self.events[-2:]]==[[25,0],[18,2]]
            self.enter(BASE+0x40716c)
            self.enter(BASE+0x40722c)
            assert not self.busy34() and not self.cbr and not self.bindings
            assert self.val(ENC+4)==0 and self.val(USER-4)==self.val(USER+76)==GUARD
            self.calls.append(self.read(USER+68,2))

    def exercise(self,kind,scale,fault='normal',rounds=1):
        self.kind,self.scale,self.rounds=kind,scale,rounds
        self.opcode,self.coverage,self.chart,self.model=1,[],None,{}
        self.scenario(fault,size=15073)
        assert len(self.calls)==(rounds if fault=='normal' else 0)
        return dict(kind=kind,scale=scale,fault=fault,complete=len(self.calls),
                    callback=self.accept,stuck=self.stuck,held=len(self.busy34()))


def run():
    tests=[Service39().exercise(kind,value) for kind in range(3) for value in (2,10,50,80,95,100,120)]
    tests.append(Service39().exercise(1,95,rounds=4))
    for fault in ('missing_input','missing_output','error','blocked'):
        tests.append(Service39().exercise(1,95,fault=fault))
    return dict(physical_pixels=False,first_scale_is_ijg_quality_unproven=True,tests=tests)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'scale.json').write_text(json.dumps(run(),indent=2)+'\n')
