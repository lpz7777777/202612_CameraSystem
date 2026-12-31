# SPDX-License-Identifier: GPL-2.0-or-later
"""Conservative capacity for the fixed 700D thumbnail profile only."""


def ceiling(prefix):
    """Include every code bit, byte stuffing, padding and even optional restart overhead."""
    assert prefix[:2] == b'\xff\xd8' and len(prefix) == 589
    assert prefix[136:155] == bytes.fromhex('ff c0 00 11 08 0078 00a0 03 012100 021101 031101')
    assert prefix[155:159] == bytes.fromhex('ff c4 01a2')
    assert prefix[575:] == bytes.fromhex('ff da 000c 03 0100 0211 0311 003f00')
    pos = 159
    tables = {}
    while pos < 575:
        name = prefix[pos]
        assert name in (0,1,16,17) and name not in tables
        tab = tables[name] = {}
        lengths = prefix[pos+1:pos+17]
        pos += 17
        for length, count in enumerate(lengths, 1):
            for _ in range(count):
                sym = prefix[pos]
                assert sym not in tab
                tab[sym] = length
                pos += 1
    assert pos == 575

    def worst(t):
        dc, ac = tables[t], tables[16+t]
        assert set(dc) == set(range(12))
        assert set(ac) == {0, 240} | {16*i+j for i in range(16) for j in range(1,11)}
        # Dynamic program on the number of AC coefficients left in this block.
        cost = [0]
        for remaining in range(1,64):
            options = [ac[0]]   # EOB
            for sym, length in ac.items():
                if sym == 0:
                    continue
                consume = 1+(sym >> 4)  # ZRL consumes exactly 16 coefficients
                if consume <= remaining:
                    options.append(length+(sym & 15)+cost[remaining-consume])
            cost.append(max(options))
        return max(code+size for size,code in dc.items()) + cost[63]

    y, c = worst(0), worst(1)
    mcus = (160//16)*(120//8)
    bytes_per_mcu = (2*y+2*c+7)//8
    # Every byte could need stuffing. Allow two extra marker bytes per MCU.
    total = len(prefix)+mcus*(2*bytes_per_mcu+2)+2
    return dict(y_bits=y, chroma_bits=c, mcus=mcus, ceiling_bytes=total)
