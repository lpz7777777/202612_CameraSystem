"""Generate the fixed Studio Q95 JPEG header and two-level Huffman lookups."""
# SPDX-License-Identifier: GPL-2.0-or-later
import hashlib
from pathlib import Path


def generate(core, output):
    # Match the exact DQT/SOF0/DHT/SOS of S29.1. Never include an APP or image.
    if hashlib.sha256(core).hexdigest() != '57dc763b33912ed21975520e18fe4536bd3ae65b6d493b11264aa08b8f1b7d6e':
        raise ValueError('not the Studio S29.1 Q95 core')
    chunks = []

    def array(name, values, kind='unsigned short'):
        chunks.append(f'static const {kind} {name}[] = {{')
        for i in range(0, len(values), 16):
            chunks.append('    ' + ','.join(map(str, values[i:i+16])) + ',')
        chunks.append('};')

    array('header', core, 'unsigned char')
    chunks.append('#define AT_HEIGHT %du' % (core.index(b'\xff\xc0') + 5))
    names = {0:'dy', 1:'dc', 16:'ay', 17:'ac'}
    i = 0
    while i < len(core):
        end = i+2+int.from_bytes(core[i+2:i+4], 'big')
        if core[i+1] == 196:
            ident = core[i+4]
            counts, symbols = core[i+5:i+21], iter(core[i+21:end])
            tab = [0]*256
            out = [0]*12
            code = 0
            for n, count in enumerate(counts, 1):
                for _ in range(count):
                    val = next(symbols)
                    if ident < 16:
                        out[val] = (code << 5) + n
                        advance = 0
                    else:
                        advance = 0 if not val else 1 + (val >> 4)
                    # 5 bits code length, 4 bits magnitude, 5 bits run+1. EOB = 0.
                    packed = n | ((val & 15) << 5) | (advance << 9)
                    base = 0
                    if n > 8:
                        prefix = code >> (n-8)
                        if tab[prefix] == 0:
                            tab[prefix] = 32768 + len(tab)
                            tab.extend([0]*256)
                        base = tab[prefix]-32768
                    l = (8 if n <= 8 else 16)-n
                    start = base+((code << l) & 255)
                    tab[start:start+(1<<l)] = [packed]*(1<<l)
                    code += 1
                code *= 2
            array(names[ident], tab)
            if ident < 16:
                array('put_'+names[ident], out)
        i = end
    Path(output).write_text('\n'.join(chunks)+'\n')
