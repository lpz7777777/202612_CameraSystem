# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the unchanged row state between old and new ARM implementations."""
from subprocess import check_call


def verify(s28, ref, opts, source, tmp):
    from check import Arm, STOCK, chart
    from pages import pages
    elf, binary = tmp/'old.elf', tmp/'old.bin'
    check_call(['arm-none-eabi-gcc', *opts, '-O2', '-mcpu=arm946e-s', '-marm',
                '-nostdlib', '-Wl,-Ttext=0x10000', '-Wl,-e,film_workspace',
                source, '-o', elf, '-lgcc'])
    check_call(['arm-none-eabi-objcopy', '-O', 'binary', elf, binary])
    s27 = Arm(elf, binary)
    s27.cpu.mem_map(0x500000, 0x200000)
    engines = [s27, s28]
    buf, saved = 0x300014, 0x390000
    ctx = s28.call('context_bytes')
    assert ctx == s27.call('context_bytes') == 144
    moves = [0, 0]
    for look in (1, 6, 9):
        stock = STOCK[look]
        for i, w in enumerate((4096, 5184)):
            h = 73
            n = s28.call('workspace', w, h)
            assert n == s27.call('workspace', w, h)
            stride = w * 3
            data = chart(w, h)
            result = bytearray()
            for y in range(2*h):
                if y in (0, 3, 43, 47, 52, h, h+11, h+32):
                    if y:
                        payload = bytes(m.mem_read(work, n))
                        m.mem_write(work, b'\xfa' * n)
                        m.mem_write(asset, b'\xbe' * len(desc))
                        i ^= 1
                    arm = engines[i]
                    m = arm.cpu
                    work, asset = 0x100010 + i*0x100000, 0x40000 + i*0x40000
                    desc, guards = pages(m, stock, [11]*3, 0x500000 + i*0x100000, seed=y)
                    m.mem_write(asset, desc)
                    args = (work, n, asset, len(desc)|0x80000000, look, w, h)
                    if y:
                        m.mem_write(saved, payload[:ctx])
                        assert arm.call('resume', *args, saved) == 1
                        m.mem_write(work+ctx, payload[ctx:])
                        moves[i] += 1
                    else:
                        assert arm.call('init', *args) == 1
                if y < h:
                    m.mem_write(buf, data[stride*y:stride*(y+1)])
                rc = arm.call('row', work, buf if y<h else 0, buf)
                assert rc in (0, 1)
                if rc:
                    result.extend(m.mem_read(buf, stride))
                if len(result) == len(data):
                    break
            assert result == ref.run(look, w, h, data)
    assert moves == [21, 21], moves
    print('PASS S27 <-> S28 ARM row state: 21 migrations each direction, 3 stocks, 4096/5184 px')
