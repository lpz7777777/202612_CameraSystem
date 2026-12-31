#!/usr/bin/env python3
"""Exercise the linked ARM scanner against actual offline 700D.115 allocator code."""
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack
import argparse
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)

root = Path(__file__).resolve().parents[3]
arg = argparse.ArgumentParser(description=__doc__)
arg.add_argument('--tree', type=Path, default=None)
arg.add_argument('--virtual', action='store_true', help='also replay a transient S34 emulator snapshot')
args = arg.parse_args()
tree = args.tree or Path((Path.home() / 'ml700d-work/s34.path').read_text().strip())
with (tree / 'platform/700D.115/build/magiclantern').open('rb') as f:
    elf = ELFFile(f)
    sym = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
    segment, = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
    addr, image = segment['p_vaddr'], segment.data()
rom = (root / 'private/rom/ROM1.BIN').read_bytes()
assert __debug__ and sha256(rom).hexdigest() == '6efb4b0c16e89d99b711f756e6b497f2901886bb25fe96e3e5135b4c5916e7b3'
vm = Uc(UC_ARCH_ARM, UC_MODE_ARM)
vm.mem_map(0, 0x400000)
vm.mem_map(0xff000000, 0x1000000)
vm.mem_write(0xff000000, rom)
vm.mem_write(0x1900, rom[0xa5e8b8:0xa5e8b8 + 0x4acdc - 0x1900])
vm.mem_write(addr, image)
vm.reg_write(UC_ARM_REG_CPSR, 0x13)
regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
stop, stack, out = 0x190000, 0x3ff000, 0x200004
base, limit = sym['_bss_end'], 0x13f7b8
total = limit - base - 8
m, region, tags = 0x4b908, 0x54820, 0x244ac
table1, table2 = 0x31804, 0x31850
malloc, free = 0xff0c82e8, 0xff0c8340
suite, chunk = 0x8b7c, 0x835c
scanning = False
passes = 0
racing = False
waits = {0x2ddc: 0, 0x2d7c: 0}
highest = 0


def put(a, *v):
    vm.mem_write(a, pack('<%dI' % len(v), *v))


def get(a):
    return unpack('<I', vm.mem_read(a, 4))[0]


def call(pc, *args):
    vm.reg_write(UC_ARM_REG_SP, stack)
    vm.reg_write(UC_ARM_REG_LR, stop)
    for r, x in zip(regs, args):
        vm.reg_write(r, x)
    vm.emu_start(pc, stop, count=500000)
    assert vm.reg_read(UC_ARM_REG_PC) == stop and vm.reg_read(UC_ARM_REG_SP) == stack
    assert not (vm.reg_read(UC_ARM_REG_CPSR) & 0xc0)
    return vm.reg_read(UC_ARM_REG_R0)


def sem(uc, pc, size, _):
    assert not scanning and uc.reg_read(UC_ARM_REG_R0) == get(m+36)
    waits[pc] += 1
    uc.reg_write(UC_ARM_REG_R0, 0)
    uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))


def entry(uc, pc, size, _):
    global passes
    passes += 1
    if passes == 2 and racing:
        put(table1, 0xff2cd428, 0xff2cd418)


def access(uc, kind, a, n, value, _):
    global highest
    if not scanning:
        return
    if stack-1024 <= a and a+n <= stack:
        highest = max(highest, stack-a)
        return
    if kind == UC_MEM_WRITE:
        assert out <= a and a+n <= out+64, 'unexpected memory write'
    else:
        assert any(lo <= a and a+n <= lo+sz for lo, sz in (
            (m, 40), (region, 8), (tags, 8), (table1, 8), (table2, 8),
            (base, limit-base), (addr, len(image)))), 'unexpected memory read'


for pc in waits:
    vm.hook_add(UC_HOOK_CODE, sem, None, pc, pc)
pc = sym['h34_scan'] & ~1
vm.hook_add(UC_HOOK_CODE, entry, None, pc, pc)
vm.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, access)


def init():
    put(region, base, 0)
    put(m+36, 0xb0004)
    put(stack, 2)
    call(0xde9c, m, base, limit-base, 8)


def snapshot(ok=True, output=out):
    global scanning, passes
    passes = 0
    canary = 0xcafebabe
    put(out-4, *([canary]*18))
    scanning = True
    result = call(sym['studio_owned_stat'], output)
    scanning = False
    assert get(out-4) == get(out+64) == canary
    data = list(unpack('<16I', vm.mem_read(out, 64)))
    assert result == int(ok), (ok, result, data)
    if not ok:
        assert data == [canary]*16
        return
    assert passes == 2
    assert data[0]+data[2] == total and sum(data[3:8:2]) == data[1] and sum(data[4:9:2]) == data[2]
    return data


init()
empty = [total, 0, 0, 0, 0, 0, 0, 0, 0, 1, total, 0, 0, 0, 0, 3]
assert snapshot() == empty
snapshot(False, 0)
print('PASS native initialization and null output')
p = call(suite, 0x220000, 4096, 0)
q = get(p+16)-4
assert get(q) == get(tags+4)
assert snapshot() == [total-96, 2, 96, 1, 40, 1, 56, 0, 0, 1, total-96, 0, 0, 0, 0, 3]
call(free, p)
assert snapshot()[3:11] == [0, 0, 1, 56, 0, 0, 2, total-96]
call(free, q)
assert snapshot() == empty
for i in range(2):
    call(suite, 0x220000+i*4096, 4096, 0)
for i in range(5):
    call(chunk, 0x240000+i*1024, 1024, 0)
assert snapshot()[1:9] == [9, 472, 2, 80, 7, 392, 0, 0]
print('PASS native suite/chunk creation, hole, coalescing, 9 blocks / 472 bytes')

for tail in (0, 8, 16):
    init()
    call(malloc, total-16-tail)
    assert snapshot()[0:11] == [0, 1, total, 0, 0, 0, 0, 1, total, 0, 0]
    init()
    call(malloc, total-16-56-tail)
    call(chunk, 0x240000, 1024, 0)
    assert snapshot()[5:7] == [1, 56+tail]
init()
ptrs = [call(malloc, x) for x in (1, 24, 32, 40, 48, 64, 72)]
assert snapshot()[11:] == [2, 1, 1, 2, 3]
for p in ptrs[::2]:
    call(free, p)
assert snapshot()[9:15] == [4, total-312, 1, 0, 1, 1]
for p in ptrs[1::2]:
    call(free, p)
assert snapshot() == empty
print('PASS absorbed tails, full pool, size bins and interleaved frees')

init()
p = call(malloc, 24)
q = call(malloc, 48)
call(free, p)
before = snapshot()
hole = base+8
block = hole+40
tests = {
    m: (0, 0xffffffff, total), m+4: (0, 0xffffffff, limit), m+8: (0, total+8),
    m+12: (0, hole+8, 0xfffffff8), m+16: (8, 0), m+20: (0, 1),
    m+28: (0, 56, 65, total+8), m+32: (0, 2, 641, 0xffffffff),
    region: (base+8, 0xffffffff), region+4: (1,), tags: (0,), tags+4: (0,),
    base: (0, total), base+4: (1,),
    table1: (0,), table1+4: (0xff2cd418,), table2: (0,), table2+4: (0xff2dfd28,),
    hole: (0, 16, 39, total+8, 0xfffffff8), hole+4: (hole, block, block+8, limit-8, 1, 0),
    block: (0, 48, 65, 72, 0xfffffff8), block+8: (0, 0xffffffff),
}
for a, values in tests.items():
    original = get(a)
    for x in values:
        assert x != original
        put(a, x)
        try:
            snapshot(False)
        except AssertionError:
            print('unexpected mutation result:', hex(a), hex(x))
            raise
        put(a, original)
    assert snapshot() == before
print('PASS', sum(map(len, tests.values())), 'rejected layouts and invalid links, output preserved')
racing = True
snapshot(False)
racing = False
assert passes == 2
assert snapshot()[15] == 2
put(table2, 0xff2dfd38, 0xff2dfd28)
assert snapshot()[15] == 0
put(table1, malloc, free)
assert snapshot()[15] == 1
put(table2, malloc, free)
assert snapshot() == before
print('PASS catalog flags, second-pass mismatch rejected')
init()
for i in range(639):
    assert call(malloc, 8)
assert snapshot()[1] == 639
assert call(malloc, 8)
snapshot(False)
assert waits[0x2ddc] == waits[0x2d7c] > 0
print('PASS 640-step ceiling, all scanner writes confined to stack and output, stack bytes', highest)

if args.virtual:
    import tempfile
    import sys
    sys.path.insert(0, str(root / 'firmware/s34/tests'))
    import body
    release = body.Release('s34')
    assert release.elf.resolve() == (tree / 'platform/700D.115/build/magiclantern').resolve()
    # All pmem files are taken from the isolated QEMU guest only, in an
    # ephemeral virtual card folder. Keep no contents, emit only counts.
    with tempfile.TemporaryDirectory() as tmp:
        body.OUTPUT = Path(tmp)
        with body.report('heap', release) as (folder, data), body.virtual_body(release.build) as media, \
                body.boot(media, folder, data, release) as b:
            b.snap('idle', 0, home=True)
            b.addresses = {'heap': (m, 40), 'bounds': (region, 8), 'tags': (tags, 8),
                           'first': (table1, 8), 'second': (table2, 8), 'pool': (base, limit-base)}
            body.run.send(b.proc, 'stop')
            try:
                state, _ = b.read()
            finally:
                body.run.send(b.proc, 'cont')
            for k, (a, n) in b.addresses.items():
                vm.mem_write(a, bytes.fromhex(state[k]))
            v = snapshot()
            assert v[1] == get(m+32) and v[2] == get(m+28) and min(v[3], v[5], v[7]) > 0
            print('PASS paused virtual camera, S34 dashboard, aggregate only', v)
