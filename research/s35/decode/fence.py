#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reference monitor for one isolated decode, tested with synthetic events only.
Does not call or modify any driver. Accept only independent observations from an
adapter that can prevent subsequent DMA and stale interrupts.
"""
from dataclasses import dataclass

U32=0xffffffff
# The synthetic time base is arbitrary. The tests depend on bounds, not units.
WORK_LIMIT=250
DRAIN_LIMIT=40
PRECHECK=('exclusive_service','try_grant','no_other_waiter','dedicated_dma',
          'input_valid','complete_layout','cache_handoff','callbacks_identifiable',
          'both_idle','reset_observable','can_mask_and_fence','writer_guard')
GOOD=frozenset(PRECHECK)
EVENTS=frozenset(('header','read_complete','jpeg_complete','write_complete'))
# Read and write stops cannot acknowledge each other. JP must be reset between
# them. These are independent observations, not assumptions from the ROM result.
STOP=('read_stop','read_ack','read_idle','reset_ack','write_stop','write_ack',
      'write_idle','irq_masked','unbind','irq_barrier','idle_recheck','cache_visible',
      'guards_intact','release_ok')
END=('quarantined','discarded','accepted')

@dataclass
class Fence:
    """Evidence model. The caller must schedule absolute timer checks even when
    the native task or DMA completion callback does not run."""
    epoch:int=0
    state:str='free'
    start:int=0
    observed:frozenset=frozenset()
    stopped:int=0
    rejected:bool=False
    stale:int=0
    note:str=''

    def begin(self,now,token,evidence):
        if not (self.state in ('free','discarded','accepted') and
                0<=now<=U32 and self.epoch<token<=U32 and evidence==GOOD):
            return False
        self.epoch=token
        self.start=now
        self.observed=frozenset()
        self.stopped=0
        self.rejected=False
        self.state='decoding'
        self.note=''
        return True

    def stop(self,now,why):
        """Prohibit more submissions. A successful frame also requires a fence."""
        self.state='stopping'
        self.start=now
        self.note=why
        self.rejected=(why!='complete')

    def quarantine(self,why):
        self.note=why
        self.rejected=True
        self.state='quarantined'

    def timer(self,now):
        if self.state not in ('decoding','stopping'):return
        if not 0<=now<=U32:
            self.quarantine('bad-clock')
            return
        elapsed=(now-self.start)&U32
        if self.state=='decoding' and elapsed>=WORK_LIMIT:
            self.stop((self.start+WORK_LIMIT)&U32,'timeout')
            elapsed-=WORK_LIMIT
        if self.state=='stopping' and elapsed>=DRAIN_LIMIT:
            self.quarantine('stop-timeout')

    def event(self,now,epoch,kind):
        self.timer(now)
        if self.state=='verify' and epoch==self.epoch:
            if kind=='cancel':self.state='discarded'
            else:self.quarantine('callback-after-fence')
            return
        if self.state not in ('decoding','stopping'):return
        if epoch!=self.epoch:
            self.stale+=1
            return
        if kind in ('guard_fault','reset_failed','lost_owner','unbind_failed','unknown_writer'):
            self.quarantine(kind)
        elif self.state=='decoding':
            if kind not in EVENTS:
                self.stop(now,kind)
                self.rejected=True
            elif kind in self.observed:
                self.stop(now,'duplicate')
            elif kind in ('write_complete','jpeg_complete') and 'header' not in self.observed:
                self.stop(now,'early-data')
            else:
                self.observed=self.observed.union((kind,))
                if self.observed==EVENTS:self.stop(now,'complete')
        elif kind in STOP:
            if kind!=STOP[self.stopped]:
                self.quarantine('stop-order')
                return
            self.stopped+=1
            if self.stopped==len(STOP):
                self.state='discarded' if self.rejected else 'verify'
        else:
            if not self.rejected:self.note='cancel-or-late-event'
            self.rejected=True

    def check_pixels(self,epoch,complete,verified):
        if self.state!='verify' or epoch!=self.epoch:return False
        # No pixels can be accepted merely because native processing returned 0.
        assert self.observed==EVENTS and self.stopped==len(STOP) and not self.rejected
        self.state='accepted' if complete and verified else 'discarded'
        return self.state=='accepted'