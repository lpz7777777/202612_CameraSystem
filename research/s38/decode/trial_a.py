#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Arm/Thumb replay using S38.1's unmodified trial.inc and real queue code."""
from power import Power,OPEN,CLOSE,REF,SLOTS
from link_test import Linked,BUILD,PLAY,WORKER
import json
import sys

class TrialA(Linked,Power):
    build=BUILD/'trial_a'
    words=32
    def submit(self):
        assert self.read(SLOTS,9)==(7,)*9 and not self.val(SLOTS+44)
        self.attempt=0
        self.peer=False
        if self.fault=='initial_owner':
            self.open()
            self.dispatch()
        super().submit()

    def ready(self):
        op=self.val(self.pending[0]+4)
        if op==dict(peer_resume=18,peer_decode=1,peer_encoder=7).get(self.fault) and not self.peer:
            saved=self.uc.context_save()
            self.open()
            self.uc.context_restore(saved)
            self.peer=True
        if op==18:
            if self.fault=='wake_timeout':
                self.stuck=True
                return False
            self.attempt+=1
            if self.fault=='slow' and self.attempt<99:return False
        return True

    def run(self,case):
        data=Linked.run(self,case)
        data.update(commands=self.opcodes,shutdowns=self.shutdowns,ref=self.val(REF),suspend=self.val(PLAY+44))
        return data

if __name__=='__main__':
    for case in sys.argv[1:]:
        print(json.dumps(TrialA().run(case)))
