#!/usr/bin/env python3
"""Execute real S33 ARM code. The only mocked calls belong to DryOS."""
from pathlib import Path
from struct import pack, unpack, unpack_from
from bisect import bisect_right
import argparse
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)


def check_modes(elf):
    """Cross-check the objdump guard on linked Thumb-1 instructions themselves.

    The ELF mapping symbols separate Thumb, ARM and embedded literal pools.
    A Thumb BL to an ARM absolute symbol bypasses interworking even if the
    linker accepted that symbol. In the 700D core, external calls from
    Thumb go through an in-image veneer or register, never a direct BL.
    """
    text = elf.get_section_by_name('.text')
    code = text.data()
    base = text['sh_addr']
    end = base + len(code)
    spans = sorted((s['st_value'], s.name[1]) for s in elf.get_section_by_name('.symtab').iter_symbols()
                   if s.name.startswith(('$a', '$t', '$d')) and base <= s['st_value'] < end)
    spans.append((end, 'x'))
    addresses = [a for a, _ in spans]
    calls = {'bl': 0, 'blx': 0}
    bad = []
    for (a, mode), (b, _) in zip(spans, spans[1:]):
        if mode != 't':
            continue
        for pos in range(a, b - 3, 2):
            hi, lo = unpack_from('<HH', code, pos - base)
            if hi & 0xf800 != 0xf000 or lo & 0xf800 not in (0xf800, 0xe800):
                continue
            swap = lo & 0xf800 == 0xe800
            delta = ((hi & 0x7ff) << 12) + ((lo & 0x7ff) << 1)
            if delta & (1 << 22):
                delta -= 1 << 23
            target = pos + 4 + delta
            if swap:
                target &= ~3
            op = 'blx' if swap else 'bl'
            calls[op] += 1
            dest = spans[bisect_right(addresses, target) - 1][1] if base <= target < end else 'external'
            if dest != ('a' if swap else 't'):
                bad.append((hex(pos), op, hex(target), dest))
    assert calls['bl'] and calls['blx'], 'missing Thumb mapping or unexpected instruction set'
    assert not bad, ('Thumb branch target mismatch', bad)
    print('PASS Thumb-1 immediate branches, ELF mapping symbols', calls)


def inspect(tree, audit=False):
    build = tree / 'platform/700D.115/build'
    with (build / 'magiclantern').open('rb') as f:
        elf = ELFFile(f)
        if audit:
            check_modes(elf)
        syms = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
        segment, = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
        addr, image = segment['p_vaddr'], segment.data()
    exports = {row.split()[1] for row in (build / 'zip/ML/modules/700D_115.sym').read_text().splitlines()}
    return syms, addr, image, exports


home = Path.home() / 'ml700d-work'
arg = argparse.ArgumentParser(description=__doc__)
arg.add_argument('--tree', type=Path, default=None)
args = arg.parse_args()
old, _, _, exports = inspect(Path((home / 's32.path').read_text().strip()))
sym, addr, image, current = inspect(args.tree or Path((home / 's33.path').read_text().strip()), audit=True)
assert __debug__ and exports <= current and 'studio_heap_stat' in current, exports - current
print('boot delta vs S32:', sym['_bss_end'] - old['_bss_end'], 'preserved exports:', len(exports))
vm = Uc(UC_ARCH_ARM, UC_MODE_ARM)
vm.mem_map(0, 0x400000)
vm.mem_map(0xff000000, 0x1000000)
vm.mem_write(addr, image)
vm.reg_write(UC_ARM_REG_CPSR, 0x13)
regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
stop, stack, output, sample = 0x190000, 0x3ff000, 0x200000, 0x210000
alloc, frees, audit = 0x200100, 0x200200, 0x200300
waits, signals, requests, releases = [], [], [], []


def write(where, *values):
    vm.mem_write(sym[where] if isinstance(where, str) else where, pack('<%dI' % len(values), *values))


def intercept(uc, pc, size, fn):
    a, b, c, d = [uc.reg_read(r) for r in regs]
    assert uc.reg_read(UC_ARM_REG_CPSR) & 0xc0 == 0, 'DryOS called inside critical section'
    result = 0
    if fn == 'take_semaphore':
        assert (a, b) in ((audit, 1), (alloc, 100))
        result = waits.pop(0)
        if isinstance(result, tuple):
            waits.insert(0, result[0])
            pending.append(result[1:])
            uc.emu_stop()
            return
    elif fn == 'give_semaphore':
        signals.append(a)
    elif fn == 'FreeMemoryResource':
        assert b == sym['freeCBR_nowait'] and not c
        releases.append(a)
    else:
        assert b == sym['allocCBR'] and d == 0x50 and a == 0x800
        requests.append((c, fn == 'AllocateContinuousMemoryResource'))
    uc.reg_write(UC_ARM_REG_R0, result)
    uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))


for fn in ('take_semaphore', 'give_semaphore', 'AllocateMemoryResource',
           'AllocateContinuousMemoryResource', 'FreeMemoryResource'):
    vm.hook_add(UC_HOOK_CODE, intercept, fn, sym[fn], sym[fn])

pending = []


def call(name, *args):
    sp = stack - (4096 if name == 'allocCBR' else 0)
    vm.reg_write(UC_ARM_REG_SP, sp)
    vm.reg_write(UC_ARM_REG_LR, stop)
    for r, x in zip(regs, args):
        vm.reg_write(r, x)
    pc = sym[name]
    while True:
        vm.emu_start(pc, stop, count=20000)
        pc = vm.reg_read(UC_ARM_REG_PC)
        if pc == stop:
            break
        assert pc == sym['take_semaphore'] and len(pending) == 1
        result, = pending.pop()
        save = vm.context_save()
        call('allocCBR', requests[-1][0], result)
        vm.context_restore(save)
    assert vm.reg_read(UC_ARM_REG_SP) == sp and not (vm.reg_read(UC_ARM_REG_CPSR) & 0xc0)
    return vm.reg_read(UC_ARM_REG_R0)


write(output, *([0xcafebabe] * 8))
assert not call('studio_heap_stat', output + 4)
write('mem_sem', audit)
assert not call('studio_heap_stat', 0)
waits.extend([1, 0, 0])
assert not call('studio_heap_stat', output + 4)
write(0x4b910, 40000)
write(0x4b920, 50000, 48000, 162)
assert not call('studio_heap_stat', output + 4)
assert vm.mem_read(output, 32) == pack('<8I', *([0xcafebabe] * 8))
write(0x4b910, 80000)
write(sym['allocators'] + 76, 96, 2)
write('studio_small_peak', 256)
assert call('studio_heap_stat', output + 4) == 1
assert unpack('<8I', vm.mem_read(output, 32)) == (0xcafebabe, 32000, 162, 50000, 96, 2, 256, 0xcafebabe)
assert signals == [audit, audit] and not waits
print('PASS native & ML counters, canaries, invalid state, lock refusal')

assert not call('suite_request', 0x800, 0) and not requests
write('alloc_sem', alloc)
write('free_sem', frees)
write(sample + 4, 0x1000)
for i in range(256):
    # Normal wake, timeout concurrent with callback, delayed wake, empty reply.
    reply = 0 if i % 4 == 3 else sample
    if i % 4 == 2:
        waits.append(0)
    waits.append((int(i % 4 == 1), reply))
    assert call('suite_request', 0x800, i % 2) == reply
    assert requests[-1][1] == i % 2 and signals.pop() == alloc and not waits
    assert not releases
print('PASS 256 alternating suites, empty replies, stale wakes, timeout races')

for i in range(4):
    waits.append(1)
    assert not call('suite_request', 0x800, i % 2)
late = [r[0] for r in requests[-4:]]
assert len(set(late)) == 4 and len(requests) == 260
assert not call('suite_request', 0x800, 0) and len(requests) == 260
for i in (2, 0, 3, 1):
    call('allocCBR', late[i], sample + 64 * i if i else 0)
    waits.append((0, sample))
    assert call('suite_request', 0x800, 1) == sample and signals.pop() == alloc
assert releases == [sample + 128, sample + 192, sample + 64]
assert signals == [audit, audit] and not waits and not any(vm.mem_read(sym['suite_requests'], 32))
print('PASS bounded exhaustion, out-of-order late replies, owned releases, slot reuse')
