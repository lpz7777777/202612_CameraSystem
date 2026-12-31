#!/usr/bin/env python3
"""Offline 700D.115 file-cache accounting. No USB, no ML hooks, no resource calls."""
import json
import sys
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

root = Path(__file__).resolve().parents[3]
rom = (root/'private/rom/ROM1.BIN').read_bytes()
assert __debug__ and sha256(rom).hexdigest() == '6efb4b0c16e89d99b711f756e6b497f2901886bb25fe96e3e5135b4c5916e7b3'
assert sys.argv[1:] in ([], ['--observed'])
base = 0xff000000


def word(a):
    return unpack_from('<I', rom, a)[0]


def target(a, opcode=0xeb):
    x = word(a)
    assert x >> 24 == opcode, hex(a)
    return (base+a+8+4*((x & 0x7fffff)-(x & 0x800000))) & 0xffffffff


def expect(at, prefix):
    assert rom.startswith(prefix.encode('ascii'), at)


# A GetCacheObject call, three tagged events, a shared callback and an
# hSuite check on the receiving SRM path. Inspect identities only.
assert target(0xcb0b4) == base + 0x23034c
expect(0xcb254, 'AddFileCacheItem')
expect(0x23066c, 'CacheOk RawJpeg')
expect(0x2306c0, 'GetCacheObject')
expect(0x230658, 'Cache->CrawThumb')
expect(0x2306ac, 'Cache->JpegThumb')
assert target(0xca9ec, 0xea) == base + 0xea9c8
assert word(0xeaa20) == 0x028f0f8f
expect(0xeac64, 'hSuite != 0')
assert word(0x230360) == 0xe2814e25 and word(0x22ffc4) == 0xe2815e25

# Same record base and offsets used by GetTotalDataSize. Every candidate
# below also goes to GetSizeOfMemorySuite on the non-null path.
for off, a in ((3292, 0x22fff4), (3196, 0x2300fc), (3340, 0x230084),
               (3264, 0x230204), (3268, 0x23021c), (3504, 0x2302b4)):
    assert word(a) == 0xe5950000+off and target(a+12) == 0x8c08

# Event 0 uses CreateList, while replacement moves matching elements to
# CacheList. A transient 12-byte event envelope is distinct from the 44-byte node.
expect(0xeff2c, './FileCache/Fcache.c')
expect(0xefc18, 'CacheList')
expect(0xefc30, 'CreateList')
expect(0xf0abc, 'fcacheReplaceFileCacheItem')
assert word(0xefdb0) == 0xe3a0000c and target(0xefdb4) == 0x76f8
assert word(0xefe00) == 0xe3a02000 and target(0xefe08) == 0x16c44
assert target(0xef4d4, 0xea) == base + 0xef504
assert target(0xef544) == target(0x228800) == base + 0x227fd4
assert target(0x228014) == base + 0xc82e8
assert target(0xf0a2c) == base + 0x227fc8
assert target(0xf0a74) == base + 0x22871c
for a, op in {
    0xefad8: 0xe5900014, 0xefb10: 0xe5900018, 0xef53c: 0xe5900018,
    0xf0a6c: 0xe5902014, 0xf0a70: 0xe5900018, 0x227fcc: 0x1590000c,
    0x228010: 0xe3a0002c, 0x228070: 0xe2800001,
    0x228770: 0xe3c1900f, 0x22877c: 0xe3c1200f, 0x228780: 0xe1520009,
    0x22883c: 0xe3560003, 0x2288b4: 0xe3500000, 0x2288b8: 0x1a000012,
    0x2288c8: 0x112fff31, 0x2288fc: 0xe2400001,
}.items():
    assert word(a) == op, hex(a)
print('PASS 3 objects, suite fields, two distinct lists, 44-byte nodes, 3 per transfer maximum')

# Artificial data only. Execute the successful selection branch and the ID
# constructor. Stop *before* queueing anything. Only debug logging is stubbed.
vm = Uc(UC_ARCH_ARM, UC_MODE_ARM)
vm.mem_map(base, len(rom))
vm.mem_write(base, rom)
vm.mem_map(0, 0x100000)
sp, info = 0xf0000, 0x20000
wr, rd = vm.reg_write, vm.reg_read
logs = []


def debug(uc, pc, size, data):
    logs.append(rd(UC_ARM_REG_R2)-base)
    wr(UC_ARM_REG_PC, rd(UC_ARM_REG_LR))


vm.hook_add(UC_HOOK_CODE, debug, None, 0x395c, 0x395c)
for flags, fields, label in ((0x10000, (3264, 3504, 3340), 0x230658),
                             (0x4, (3196, 3268, 3292), 0x2306ac)):
    for absent in (None, 0, 1, 2):
        logs.clear()
        wr(UC_ARM_REG_SP, sp)
        wr(UC_ARM_REG_R4, info+592)
        wr(UC_ARM_REG_R7, info+764)
        wr(UC_ARM_REG_R5, sp)
        wr(UC_ARM_REG_R6, sp+8)
        wr(UC_ARM_REG_R8, sp+4)
        vm.mem_write(info+764+1240, pack('<I', flags))
        for i, offset in enumerate(fields):
            vm.mem_write(info+592+offset, pack('<I', 0 if i == absent else 100+i))
        vm.emu_start(base+0x2303ec, base+0x2305d8, count=150)
        assert rd(UC_ARM_REG_PC) == base+0x2305d8 and label in logs
        assert rd(UC_ARM_REG_R0) == int(absent is not None)
        if absent is not None:
            continue
        wr(UC_ARM_REG_R6, 0x1234567e)
        for i, pc in enumerate((0xcb0dc, 0xcb10c, 0xcb13c)):
            vm.emu_start(base+pc, base+0xefd84, count=20)
            assert rd(UC_ARM_REG_PC) == base+0xefd84
            assert rd(UC_ARM_REG_R0) == 0x12345677+i
            assert rd(UC_ARM_REG_R1) == 100+i
            assert rd(UC_ARM_REG_R2) == base + 0xca9e4
    print('PASS', rom[label:label+16].decode(), 'tag 8, tags 7/8/9 and three missing-input cases')

# Stop at the branch boundary before the eviction helper runs.
for count in (0, 87, 89, 90, 91, 92, 93, 98):
    wr(UC_ARM_REG_R4, count)
    vm.emu_start(base+0xf0a58, base+0xf0a64, count=3)
    if count <= 90:
        assert rd(UC_ARM_REG_PC) == base+0xf0a64
    else:
        assert rd(UC_ARM_REG_PC) == base+0xeeffc and rd(UC_ARM_REG_R0) == count-90
print('PASS trim requested only above 90 existing entries, no eviction executed')

# S33 measured totals do not identify owners. Predict the per-class deltas
# independently so the runtime records can falsify the hypothesis.
samples = json.loads((root/'private/organization/s33-tests/heap-summary.json').read_text(encoding='utf8'))
node = (44+16+7) & ~7
assert node == 64
for row in samples:
    phase, = [x for x in row['stages'] if x['start']=='handoff' and x['end']=='canon_done']
    chunks = phase['used_count']-6
    prediction = 3*node+3*40+chunks*56
    tail = -phase['small']-prediction
    assert chunks >= 3 and tail in (0,8,16)
    print(row['number'], 'hypothesis only: nodes=3 suites=3 chunks=%d minimum=%d residual=%d'
          % (chunks, prediction, tail))


def compare(record):
    """A compatible net change does not identify the owner of each block."""
    h, p = record['header'], record['phases']
    assert h['magic'] == 0x34344853 and h['version'] == 1 and h['slots'] == 7
    stages = ('handoff', 'canon_done')
    if not h['seq'] or not all(p.get(k, {}).get('valid') for k in stages):
        return 'not sampled'
    assert h['file'] == h['before'] % 9999 + 1
    a, b = [p[k] for k in stages]
    assert a['used_bytes'] + a['small'] == b['used_bytes'] + b['small']
    def delta(key):
        return b[key] - a[key]
    counts = tuple(delta(c+'_count') for c in ('suite', 'chunk', 'other'))
    charged = tuple(delta(c+'_bytes') for c in ('suite', 'chunk', 'other'))
    assert sum(counts) == delta('used_count') and sum(charged) == -delta('small')
    tails = tuple(size-num*charge for size, num, charge in zip(charged, counts, (40,56,64)))
    bins = tuple(delta(k) for k in ('other_le40','other_48','other_56','other_64_80'))
    compatible = (counts[0] == counts[2] == 3 and counts[1] >= 3 and bins == (0,0,0,3)
                  and all(0 <= t <= 16*n and not t%8 for t,n in zip(tails, counts)))
    change = (p['idle']['used_bytes']-b['used_bytes']) if p.get('idle',{}).get('valid') else None
    return dict(counts=counts, charged=charged, bins=bins, compatible=compatible, after=change)


if sys.argv[1:]:
    paths = sorted((root/'private/studio-link/samples').glob('*/native.json'))
    if not paths:
        print('No native.json samples, no field conclusion.')
    for path in paths:
        obj = json.loads(path.read_text(encoding='utf-8-sig'))
        print('field', obj['header']['file'], compare(obj))
