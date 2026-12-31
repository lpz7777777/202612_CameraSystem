# SPDX-License-Identifier: GPL-2.0-or-later
"""Capture the 648x432 view produced by the quantized encoder DCTs."""
from arm import Arm, ROW, ARENA

class Screen(Arm):
    def __init__(self, elf, counter):
        super().__init__(elf)
        self.counter=counter
        self.rgb=bytearray()
        self.cost=0
        self.lines=0

    def call(self,name,*args):
        status=super().call(name,*args)
        if name=='js_write' and status:
            self.lines+=1
            if self.lines%8==0:
                before=self.counter.value
                self.uc.mem_write(ROW+1944,b'!canary!')
                assert super().call('js_screen',ARENA,ROW)
                self.rgb.extend(self.uc.mem_read(ROW,1944))
                assert self.uc.mem_read(ROW+1944,8)==b'!canary!'
                self.cost+=self.counter.value-before
            elif self.lines==1:
                assert not super().call('js_screen',ARENA,ROW)
        return status
