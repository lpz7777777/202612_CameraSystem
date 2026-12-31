#!/usr/bin/env python3
"""Check direct Thumb-1 calls in the linked 700D ARMv5TE firmware.

Use ELF mapping symbols, not STT_FUNC alone. Some ML ARM assembler routines
are NOTYPE and literal pools are not code. ARMv5 BL preserves state, BLX
immediate switches to ARM. Follow GNU ld's Thumb-entry BX PC veneers.
Check literal addresses at register-indirect calls to the four Canon lock
APIs. Dynamic callbacks still need runtime tests and are counted separately.

source ~/ml700d-work/env.sh
python3 -B firmware/s27/test_interwork.py [path/to/magiclantern]
"""
import argparse
from bisect import bisect_right
from collections import Counter
import hashlib
from pathlib import Path
import re
import struct
import sys

work = Path.home() / 'ml700d-work'
sys.path.append(str(work / 'env/usr/lib/python3/dist-packages'))
from elftools.elf.elffile import ELFFile

# These two .word-encoded ARMv5 libc functions are tagged $d by gas.
# Pin their exact verified bodies, including the BX LR return, instead of
# trusting symbol names or accepting arbitrary branches into data.
ARM_WORDS = {
    "memcmp": (56, "388900f1425baa750e10adc032590e52d3ad2f837e5d3521429bfd88c95b47c0"),
    "strchr": (44, "ae4177d4dbf80264725b1e0dc4bc7f88d82ca6dc26b4573e273205a5cab07ec4"),
}


def signed(value, bits):
    sign = 1 << (bits - 1)
    return (value ^ sign) - sign


def audit(elf):
    if elf['e_machine'] != 'EM_ARM' or not elf.little_endian or elf['e_type'] != 'ET_EXEC':
        raise ValueError('Expected linked little-endian ARM ELF')
    text = elf.get_section_index('.text')
    if any(i != text and sec['sh_flags'] & 4 and sec['sh_size']
           for i, sec in enumerate(elf.iter_sections())):
        raise ValueError('Unexpected executable section outside .text')
    data = elf.get_section(text).data()
    start = elf.get_section(text)['sh_addr']
    end = start + len(data)
    mapping, names, external = {}, {}, {}
    for sym in elf.get_section_by_name('.symtab').iter_symbols():
        addr, name = sym['st_value'], sym.name
        if sym['st_shndx'] == 'SHN_ABS':
            external[name] = addr
        if sym['st_shndx'] != text:
            continue
        if re.match(r'^\$[atd](?:\.|$)', name):
            if mapping.setdefault(addr, name[1]) != name[1]:
                raise ValueError(f'Conflicting mapping at {addr:#x}')
        elif name and not name.startswith('$'):
            names[addr & ~1] = name
    blocks = sorted(mapping) + [end]
    if blocks[0] != start:
        raise ValueError(f'Missing mapping at {start:#x}')

    def state(addr):
        return mapping[blocks[bisect_right(blocks, addr)-1]] if start <= addr < end else '?'

    def verified_arm(addr):
        key = names.get(addr)
        if state(addr) != 'd' or key not in ARM_WORDS:
            return state(addr) == 'a'
        size, digest = ARM_WORDS[key]
        return hashlib.sha256(data[addr-start:addr-start+size]).hexdigest() == digest

    def lock_literal(site):
        # BLX r3 may call a Canon lock via LDR r3,[pc,#imm], with zero to two
        # r0/r1 argument loads between. Stop on any other instruction. This
        # checks the linked literal, not control flow at arbitrary callbacks.
        for pos in (site-2, site-4, site-6):
            if state(pos) != 't':
                break
            prev = struct.unpack_from('<H', data, pos-start)[0]
            if prev & 0xff00 == 0x4b00:
                address = ((pos+4) & ~3) + (prev & 255)*4
                if state(address) != 'd':
                    raise ValueError(f'Expected ARM pointer at {address:#x}')
                return struct.unpack_from('<I', data, address-start)[0]
            # LDR r0,[Rn,#imm], LDR r1,[sp,#imm] or MOVS r1,#0.
            if prev & 0xf807 != 0x6800 and prev & 0xff00 != 0x9900 and prev != 0x2100:
                break
        return None

    locks = {external[name] for name in ('take_semaphore', 'give_semaphore',
                                          'AcquireRecursiveLock', 'ReleaseRecursiveLock')}
    counts, invalid, veneers, rom = Counter(), Counter(), set(), set()
    for pc, limit in zip(blocks, blocks[1:]):
        if mapping[pc] != 't':
            continue
        while pc < limit:
            op = struct.unpack_from('<H', data, pc-start)[0]
            site, pc = pc, pc+2
            if op & 0xff87 == 0x4780:
                counts['BLXreg'] += 1
                addr = lock_literal(site) if op == 0x4798 else None
                if addr is not None:
                    if addr & 3 or addr not in locks:
                        invalid['BLX literal', addr] += 1
                    counts['locks'] += 1
            if op & 0xf800 != 0xf000:
                continue
            tail = struct.unpack_from('<H', data, pc-start)[0]
            pc += 2
            if pc > limit or tail & 0xf800 not in (0xf800, 0xe800):
                raise ValueError(f'Bad Thumb-1 call at {site:#x}')
            dest = site+4+signed(((op & 0x7ff) << 12) | ((tail & 0x7ff) << 1), 23)
            kind = 'BL' if tail & 0x1000 else 'BLX'
            if kind == 'BLX':
                dest &= ~3
            counts[kind] += 1
            expected = 't' if kind == 'BL' else 'a'
            if state(dest) != expected:
                invalid[kind, dest] += 1
            elif kind == 'BL' and struct.unpack_from('<H', data, dest-start)[0] == 0x4778:
                branch = struct.unpack_from('<I', data, dest+4-start)[0]
                if dest & 3 or state(dest+4) != 'a':
                    raise ValueError(f'Unexpected BX PC veneer at {dest:#x}')
                if branch >> 24 == 0xea:  # ARM B
                    target = dest+12+signed(branch & 0xffffff, 24)*4
                    if not verified_arm(target):
                        invalid['veneer', target] += 1
                    veneers.add(dest)
                elif branch == 0xe51ff004:  # LDR PC,[PC,#-4] to Canon ROM
                    target = struct.unpack_from('<I', data, dest+8-start)[0]
                    name = names[dest].removeprefix('__').removesuffix('_veneer')
                    if (state(dest+8) != 'd' or target & 3 or target < 0xff000000 or
                            external.get(name) != target):
                        invalid['ROM', target] += 1
                    rom.add(dest)
                else:
                    raise ValueError(f'Unexpected veneer branch at {dest:#x}')
    if not counts['BL']:
        raise ValueError('No Thumb BL instructions found; expected an S27 mixed-state build')
    print(f"Thumb BL={counts['BL']} BLX={counts['BLX']} ARM veneers={len(veneers)} "
          f"ROM stubs={len(rom)} indirect BLX={counts['BLXreg']} "
          f"({counts['locks']} lock literals, {counts['BLXreg']-counts['locks']} dynamic)")
    for (kind, dest), count in sorted(invalid.items()):
        symbol = names.get(dest) or next((n for n, a in external.items() if a == dest), '?')
        print(f"FAIL {kind} -> {state(dest)} {dest:#x} {symbol} x{count}")
    if invalid:
        raise SystemExit(f'{sum(invalid.values())} unsafe direct call(s)')
    print('PASS all linked Thumb-1 direct calls and ARM veneer targets')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('elf', type=Path, nargs='?')
    path = parser.parse_args().elf or (
        Path((work / 's27.path').read_text().strip()) / 'platform/700D.115/build/magiclantern')
    with path.open('rb') as binary:
        audit(ELFFile(binary))
