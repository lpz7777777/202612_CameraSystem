# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent, deliberately restricted SOF0 4:2:2 decoder for the guest.
This is a software surrogate for the JPEG unit, not a DIGIC implementation.
Only a deterministic local test vector is expected here. No camera samples.
"""

from math import cos, sqrt, pi, floor

ZIG = tuple(
    sorted(range(64), key=lambda p: (p // 8 + p % 8, p // 8 if (p // 8 + p % 8) % 2 else -(p // 8)))
)
M = [[cos((2 * x + 1) * u * pi / 16) / (2 if u else sqrt(8)) for u in range(8)] for x in range(8)]


def transform(q):
    t = [[sum(q[v * 8 + u] * a[u] for u in range(8)) for a in M] for v in range(8)]
    return bytes(
        min(255, max(0, floor(128.5 + sum(t[v][x] * a[v] for v in range(8)))))
        for a in M
        for x in range(8)
    )


def decoder(payload):
    """Read the complete R25 buffer including zero fill after EOI."""
    assert payload[:2] == b"\xff\xd8"
    i = 2
    qt, ht, ids, scan = {}, {}, [], []
    while True:
        assert payload[i] == 255
        mark = payload[i + 1]
        n = int.from_bytes(payload[i + 2 : i + 4], "big")
        assert n >= 2 and i + 2 + n <= len(payload)
        b = payload[i + 4 : i + 2 + n]
        i += 2 + n
        if mark == 0xC0:
            assert b[:6] == b"\x08\x00\x78\x00\xa0\x03" and len(b) == 15
            ids = [tuple(b[k : k + 3]) for k in (6, 9, 12)]
            assert [e[1] for e in ids] == [0x21, 0x11, 0x11]
        elif mark == 0xDB:
            while b:
                assert b[0] < 4 and len(b) >= 65
                qt[b[0]] = b[1:65]
                b = b[65:]
        elif mark == 0xC4:
            while b:
                key = b[0]
                freq = b[1:17]
                assert len(freq) == 16 and sum(freq) <= 256
                table = ht[key] = {}
                code = 0
                k = 17
                for size, f in enumerate(freq, 1):
                    for _ in range(f):
                        table[size, code] = b[k]
                        k += 1
                        code += 1
                    code *= 2
                b = b[k:]
        elif mark == 0xDA:
            assert len(b) == 10 and b[0] == 3 and b[-3:] == b"\0?\0"
            scan = [tuple(b[k : k + 2]) for k in (1, 3, 5)]
            assert [e[0] for e in scan] == [e[0] for e in ids]
            break
        elif mark == 0xDD:
            assert b == bytes(2)
        else:
            assert 0xE0 <= mark <= 0xEF or mark == 0xFE, hex(mark)
    end = payload.index(b"\xff\xd9", i)
    assert not any(payload[end + 2 :])
    body = payload[i:end].replace(b"\xff\0", b"\xff")
    pos = 0

    def bits(n):
        nonlocal pos
        val = 0
        for _ in range(n):
            val = val * 2 + ((body[pos // 8] >> (7 - pos % 8)) & 1)
            pos += 1
        return val

    def symbol(key):
        table = ht[key]
        value = 0
        for size in range(1, 17):
            value = value * 2 + bits(1)
            if (size, value) in table:
                return table[size, value]
        raise ValueError("invalid Huffman symbol")

    def signed(n):
        if n == 0:
            return 0
        v = bits(n)
        return v if (v >> (n - 1)) else v + 1 - (1 << n)

    last = [0, 0, 0]

    def read_block(z):
        dc = scan[z][1] >> 4
        ac = 16 + (scan[z][1] & 15)
        weight = qt[ids[z][2]]
        last[z] += signed(symbol(dc))
        q = [last[z] * weight[0]] + [0] * 63
        j = 1
        while j < 64:
            s = symbol(ac)
            if not s:
                break
            if s == 240:
                j += 16
                continue
            j += s >> 4
            assert j < 64 and (s & 15)
            q[ZIG[j]] = signed(s & 15) * weight[j]
            j += 1
        return transform(q)

    planes = [bytearray(19200), bytearray(9600), bytearray(9600)]
    for my in range(15):
        for mx in range(10):
            for z, blocks in enumerate((2, 1, 1)):
                pitch = 80 * blocks
                for sub in range(blocks):
                    tile = read_block(z)
                    for y in range(8):
                        p = (my * 8 + y) * pitch + 8 * (mx * blocks + sub)
                        planes[z][p : p + 8] = tile[y * 8 : y * 8 + 8]
    spare = 8 * len(body) - pos
    assert 0 <= spare < 8 and bits(spare) == (1 << spare) - 1
    y, cb, cr = planes
    packed = bytearray(38400)
    # Camera hypothesis only. Signed U and V, unsigned full-range Y.
    packed[::4] = bytes(b ^ 128 for b in cb)
    packed[1::2] = y
    packed[2::4] = bytes(b ^ 128 for b in cr)
    return bytes(packed)


def compare(out, reference):
    """Undo the assumed packing, compare every sample to independent IJG ISLOW."""
    assert len(out) == len(reference) == 38400
    actual = out[1::2] + bytes(x ^ 128 for x in out[::4] + out[2::4])

    def stats(a, b):
        diff = [abs(x - y) for x, y in zip(a, b)]
        return dict(maximum=max(diff), total=sum(diff), changed=sum(d != 0 for d in diff))

    return {
        channel: stats(actual[a:b], reference[a:b])
        for channel, a, b in [("Y", 0, 19200), ("Cb", 19200, 28800), ("Cr", 28800, 38400)]
    }
