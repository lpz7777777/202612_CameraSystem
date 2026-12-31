"""700D.115 local dump + saved heap samples only. No device I/O."""
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

ROOT = Path(__file__).resolve().parents[3]
rom = (ROOT / 'private/rom/ROM1.BIN').read_bytes()
assert __debug__ and sha256(rom).hexdigest() == '6efb4b0c16e89d99b711f756e6b497f2901886bb25fe96e3e5135b4c5916e7b3'


def off(addr):
    if 0x1900 <= addr < 0x4acdc:
        return addr - 0x1900 + 0xa5e8b8
    assert 0xff000000 <= addr <= 0xfffffffc
    return addr - 0xff000000


def word(addr):
    return unpack_from('<I', rom, off(addr))[0]


def branch(pc):
    op = word(pc)
    assert op >> 24 == 0xeb
    signed = (op & 0x7fffff) - (op & 0x800000)
    return (pc + 8 + signed * 4) & 0xffffffff


assert [word(0xff0c00e8 + i*4) for i in range(3)] == [0xffa5e8b8, 0x1900, 0x4acdc]
assert branch(0xff0c8274) == 0xde9c and word(0xff0c826c) == 0xe3a03008
assert branch(0xff0c830c) == 0xdf24 and word(0xff0c8378) == 0x4b908
for pc, expected in {
    0xde9c: 0xe2833007, 0xdea0: 0xe3c33007, 0xdea8: 0xe2833008, 0xdeac: 0xe5803010,
    0xdf44: 0xe2811007, 0xdf48: 0xe3c12007, 0xdf74: 0xe1560004, 0xdf7c: 0xd1a02005,
    0xdf90: 0xe5812000, 0xdfc4: 0xe2810008, 0xff0c8320: 0x15844000,
    0xff0c8324: 0x12844008, 0x836c: 0xe3a00028, 0x8b8c: 0xe3a00018,
    0x83b0: 0xe5900004, 0x8bcc: 0xe5900000,
}.items():
    assert word(pc) == expected, hex(pc)
assert branch(0x8370) == branch(0x8b90) == 0xff0c82e8
assert branch(0x8be0) == 0x835c
table = word(0x82fc)
for slot, name in enumerate((b'MemSuite', b'MemChunk')):
    start = off(word(table + 4*slot))
    assert rom[start:start+9] == name + bytes(1)
print('PASS pool header 16, alignment 8, suite 24+16, chunk 40+16')

# File catalog allocator pairs are initialized to malloc/free in the ROM
# image, but two boot paths may replace them with alternate pool functions.
for location, defaults in ((0xff2cd708, 0x31804), (0xff2dfe70, 0x31850)):
    assert word(location) == defaults
    assert (word(defaults), word(defaults + 4)) == (0xff0c82e8, 0xff0c8340)
    assert word(location + 4) != word(defaults) and word(location + 8) != word(defaults + 4)
assert branch(0xff2cd44c) == branch(0xff2dfd5c) == 0x6f04
print('PASS alternate catalog allocator paths present')

for p in sorted((ROOT / 'private/studio-link/samples').glob('*/heap.json')):
    sample = json.loads(p.read_text(encoding='utf8'))
    h, phases = sample['header'], sample['phases']
    if h.get('magic') != 0x33334853 or h['mask'] != 511:
        continue
    def delta(left, right):
        a, b = phases[left], phases[right]
        return b['used_count'] - a['used_count'], a['small'] - b['small']
    print(h['file'], 'blocks/bytes', 'capture', delta('handoff', 'canon_done'),
          'working', delta('start', 'jpeg_open'), 'net post-capture', delta('canon_done', 'idle'))
    # Illustrative only. Assumes no releases and no other object types.
    blocks, size = delta('handoff', 'canon_done')
    fits = []
    for suites in range(1, blocks):
        chunks = blocks - suites
        tail = size - 40 * suites - 56 * chunks
        if chunks >= suites and 0 <= tail <= 16 * blocks and not tail % 8:
            fits.append((suites, chunks, tail))
    print('possible (suite, chunk, absorbed tail), not identification:', fits)
