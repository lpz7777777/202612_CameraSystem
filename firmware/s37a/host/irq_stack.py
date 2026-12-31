"""Offline S37.1 replay. Uses the retained S35 Unicorn harness and local ELF.
Run from WSL after building S37.1 and verifying its release manifest.
No real camera, USB access or actual RAM is used. The timer service is mocked.
"""
from pathlib import Path
from collections import Counter

root = Path(__file__).resolve().parents[3]
prior = root/'private/organization/s35-tests/irq_stack.py'
assert __debug__


def bind(source, key, value):
    assert source.count(key) == 1, key
    return source.replace(key, value)


# Keep the original bounds, hooks, ARM shadow reader, register simulation,
# ELF loader and stack measurements. Replace only the two source bases and
# the scenario in the historical harness. The simulated data never leave RAM.
code = prior.read_text().split("    tick('stale',22)")[0]
code = bind(code, '0x42000000,0x44000000,0x46000000',
            '0x42000000,0x42000000+17915904,0x46000000')
code = bind(code, "6144 if version=='s35' else 4096", '14592')
code = bind(code, 'first,thumb,second = [r for r in rows if r', 'first,thumb,second,*_ = [r for r in rows if r')
code = bind(code, "prior,after = [r for r in rows if r['read']==25 and r['shadow'][-1]==3]",
            "prior,*_,after = [r for r in rows if r['read']==25 and r['shadow'][-1]==3]")
code += '''    return exercise(source,digest,vm,sym,put,get,active,tick,ticks,calls,
                    reads,allowed,first,thumb,second,prior,after)
'''
exec(compile(code, str(prior), 'exec'), globals())


def exercise(source,digest,vm,sym,put,get,active,tick,ticks,calls,
             reads,allowed,first,thumb,second,prior,after):
    assert first['read_dims']==second['read_dims'] and first['first_tick'] < thumb['first_tick']
    upper = 0x02000000
    lower = 0x40000000 + upper + 17915904
    start = first['first_tick']
    line = 0x210000

    def reset():
        vm.mem_write(DMA,bytes(14592))
        put(DMA+4,23)
        put(DMA+16,start-1)
        put(DMA+3200+12,3)
        put(DMA+3200+28,3221)
        put(GRID+4,23)
        put(sym['d5_active'],23)
        put(sym['lab_job_serial'],3)
        put(sym['lab_job_done'],3)
        put(sym['h33_armed'],23)
        active(first,upper)
        reads.clear()

    def begin(count=8):
        reset()
        for _ in range(count):
            tick('upper')
        assert get(GRID+24)==(1<<count)-1 and len(reads)==count*16

    def rgb(y):
        vm.reg_write(UC_ARM_REG_SP, STACK)
        vm.reg_write(UC_ARM_REG_LR, STOP)
        vm.reg_write(UC_ARM_REG_R0, y)
        vm.reg_write(UC_ARM_REG_R1, line)
        vm.emu_start(sym['s35_ref'],STOP,count=5000)
        assert vm.reg_read(UC_ARM_REG_PC)==STOP and vm.reg_read(UC_ARM_REG_SP)==STACK

    tick('stale',22)
    assert get(DMA+16)==0
    tick('idle')
    put(0xc0400008,2)
    active(first,upper)
    tick('before_job')
    assert not reads
    reset()
    vm.mem_write(line,b'\xa5'*(5184*3))
    rgb(104)
    assert not get(GRID+48) and not any(vm.mem_read(GRID+1152,768))
    for reason in ('dcf','partial','gap','late','backward','off_by_word','invalid'):
        begin(7 if reason=='partial' else 8)
        n = len(reads)
        addr = lower
        if reason=='dcf':
            active(thumb,0x47000000)
            tick('DCF')
        elif reason=='gap':
            put(DMA+16,start+19)  # previous at start+7, next at start+20
        elif reason=='late':
            # Keep the first address active throughout, then change at +111.
            for offset in range(17,108,10):
                put(DMA+16,start+offset-1)
                tick('still_upper')
            put(DMA+16,start+110)
        elif reason=='backward':
            addr=0x41fff000
        elif reason=='off_by_word':
            addr=lower+4
        elif reason=='invalid':
            reset()
            n=0
            addr=0xff000000
        active(first,addr)
        tick('reject_'+reason)
        active(second,lower)
        tick('later_pass')
        assert len(reads)==n and not get(GRID+28), reason
    begin()
    reset()
    first_seg=dict(first,write_dims=[[0,0],[88,4095],[0,0]])
    further=dict(first,write_dims=[[0,0],[6588,4095],[0,0]],wflags=0x20000003)
    put(0x31760,0xff4241fc,0xff2c3018,0xff2c301c,0xff4241ac)
    put(0x39a8c+56,6789123)
    active(first_seg,upper,0x07000000)
    for _ in range(7):tick('segment_first')
    assert get(GRID+24)==127
    assert get(DMA+6020+16)&(1<<29|1<<7)==(1<<29|1<<7)
    assert get(DMA+6020+1056)==1 and get(DMA+6020+1068)==6789123
    active(further,upper,0x08000000)
    tick('segment_next')
    assert get(GRID+24)==255
    for _ in range(50):tick('segment_next')
    active(further,lower,0x08000000)
    for _ in range(8):tick('segment_lower')
    assert get(GRID+28)==255 and get(GRID+20)==0 and len(reads)==256
    begin()
    put(sym['h33_armed'],24)
    rgb(104)
    assert get(GRID+48)==0
    put(sym['h33_armed'],23)
    # Actual transition time is unknown. Place a synthetic transition with
    # the real first geometry and stable contiguous bases. Last row at +110.
    for offset in range(17,98,10):
        put(DMA+16,start+offset-1)
        tick('still_upper')
    active(first,lower)
    put(DMA+16,start+102)
    for _ in range(8):
        tick('lower')
    assert get(GRID+28)==255 and get(DMA+16)==start+110 and len(reads)==256
    active(thumb,0x47000000)
    tick('DCF')
    active(second,0x47000000)
    tick('later_pass')
    assert len(reads)==256
    active(prior,0x08000000,0x06000000)
    tick('W18')
    active(after,0x46000000)
    for _ in range(8):
        tick('reduced')
    assert get(DMA+12)==0 and get(sym['d5_active'])==23
    put(DMA+16,4999)
    tick('stop')
    assert get(DMA+12)==1 and not get(sym['d5_active'])
    assert Counter(reads)=={addr:2 for addr in allowed} and len(reads)==512
    assert [get(GRID+128+4*i) for i in range(256)]==list(range(0x5a000000,0x5a000100))
    assert [get(GRID+24+4*i) for i in range(3)]==[255]*3 and get(GRID+20)==0
    expected=bytearray(768)
    for y in range(3456):
        sub=(y-104)%216
        if sub<2:
            row=y//216
            for x in range(8):
                val=bytes((x,row,sub+17))
                vm.mem_write(line+3*(320+640*x+sub),val)
                offset=sub*384+row*24+x*3
                expected[offset:offset+3]=val
        rgb(y)
    assert bytes(vm.mem_read(GRID+1152,768))==expected
    assert get(GRID+48)==get(GRID+52)==65535
    # Also run with a current probe. The original grid aliases the top left
    # of the R28 tiles, so use a multiset to verify every single read.
    second_pass = Counter(reads)
    pages = {a >> 12 for a in allowed}
    offsets = []
    for i in range(24):
        x,y,stride,base = (320+640*(i%8),104+216*i,10368,upper+0x40000000) if i<16 else (112+240*(i-16),40+160*(i-16),3888,0x46000000)
        for r in range(8):
            for col in range(8):
                a=base+(y+r)*stride+2*x+4*col
                if a>>12 not in pages:
                    vm.mem_map(a & ~4095,4096)
                    pages.add(a>>12)
                allowed.add(a)
                second_pass[a]+=2
                offsets.append(a)
                put(a,0x37000000+len(offsets))
    reset()
    blocks=DMA+7156
    put(blocks+4,23)
    for _ in range(8):tick('tile_upper')
    for offset in range(17,98,10):
        put(DMA+16,start+offset-1)
        tick('still_upper')
    active(first,lower)
    put(DMA+16,start+102)
    for _ in range(8):tick('tile_lower')
    active(prior,0x08000000,0x06000000)
    tick('tile_W18')
    active(after,0x46000000)
    for _ in range(8):tick('tile_reduced')
    assert get(blocks+16)==0xffffff and get(blocks+20)==0,hex(get(blocks+16))
    assert Counter(reads)==second_pass
    assert [get(blocks+64+4*k) for k in range(1536)]==list(range(0x37000001,0x37000601))
    print('PASS MCU coordinates, exact row order and 3072 additional reads')
    peak=max(t[1] for t in ticks),max(t[2] for t in ticks)
    print('PASS S37.1',digest[:12],source,'256 synthetic words read twice, 3456 RGB rows, 7 denied cases')
    print('  stack peak SP delta / written depth (bytes)',*peak)
    print('  stack by path:',{k:max(t[1] for t in ticks if t[0]==k) for k in dict.fromkeys(t[0] for t in ticks)})
    print('  SP delta on entry:',{k:sorted(v) for k,v in calls.items()})
    return peak


if __name__=='__main__':
    results = [check('s37a',source) for source in SOURCES + ('20261222-234034-177921','20261222-234300-124545')]
    assert max(p for p,w in results)<=288 and max(w for p,w in results)<=288, results
    print('PASS synthetic callback only. Excludes interrupt entry, caller, nested IRQs, '
          'timer service internals, other paths, actual hardware and real stack capacity.')
