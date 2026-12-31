# SPDX-License-Identifier: GPL-2.0-or-later
"""Canon 700D baseline 4:2:2 coefficient reader. Local files only, no camera API.

Parse the *entire* scan so that DC predictors, stuffing, padding, and EOI are
verified even for a sparse request. No RGB conversion, EXIF orientation,
interpolation, JPEG library or camera-specific quantization tables are used.
"""
from dataclasses import dataclass
from struct import unpack_from

import numpy as np

ZIG = tuple(sorted(range(64), key=lambda p: (p // 8 + p % 8,
                                             p // 8 if (p // 8 + p % 8) % 2 else -(p // 8))))
UNZIG = np.argsort(ZIG)
x, u = np.arange(8), np.arange(8)[:, None]
DCT = np.cos((2 * x + 1) * u * np.pi / 16) / 2
DCT[0, :] /= np.sqrt(2)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def huffman(freq, syms, ac):
    check(len(freq) == 16 and 1 <= len(syms) <= 256 and
          sum(freq) == len(syms) == len(set(syms)), 'bad DHT')
    read, write = [None] * 65536, {}
    code = idx = 0
    for length, count in enumerate(freq, 1):
        code <<= 1
        check(code + count < 1 << length, 'oversubscribed DHT')
        for _ in range(count):
            s = syms[idx]
            n, run = s & 15, s >> 4
            check((s in (0, 240) or 1 <= n <= 10) if ac else s <= 11, 'non-baseline DHT')
            # total prefix + extra bits, AC coefficient advance (65 = EOB),
            # extra bits, high-bit threshold, one's complement mask.
            advance = (run + 1) if s else 65
            start = code << (16 - length)
            end = (code + 1) << (16 - length)
            read[start:end] = [(length + n, advance, n, (1 << n) >> 1, (1 << n) - 1)] * (end - start)
            write[s] = (code, length)
            code += 1
            idx += 1
    return read, write


@dataclass
class Frame:
    width: int
    height: int
    header: bytes
    scan: bytes
    qt: np.ndarray
    books: list

    def coefficients(self, locations=None):
        """Return N×4×8×8 quantized blocks in requested order, as Y0 Y1 Cb Cr."""
        cols = self.width // 16
        mcus = cols * (self.height // 8)
        if locations is None:
            check(mcus <= 4096, 'sparse request required')
            locations = [(i % cols * 16, i // cols * 8) for i in range(mcus)]
        check(1 <= len(locations) <= 4096, 'bad sample count')
        wanted = {}
        for i, (a, b) in enumerate(locations):
            check(type(a) is type(b) is int and 0 <= a < self.width and 0 <= b < self.height
                  and not a % 16 and not b % 8, 'misaligned or invalid MCU location')
            wanted[(b // 8) * cols + a // 16] = i
        check(len(wanted) == len(locations), 'duplicate MCU')
        body = self.scan.replace(b'\xff\0', b'\xff')
        check(body.replace(b'\xff', b'\xff\0') == self.scan, 'unescaped marker in scan')
        bits = len(body) * 8
        body += bytes(8)
        tables = [(c, dc[0], ac[0]) for c, dc, ac in self.books]
        last = [0, 0, 0]
        pos = 0
        out = [None] * len(wanted)
        try:
            for i in range(mcus):
                keep = i in wanted
                if keep:
                    blocks = out[wanted[i]] = []
                for channel, dc, ac in tables:
                    head = unpack_from('>Q', body, pos >> 3)[0] << (pos & 7)
                    step, _, _, bias, mask = dc[(head >> 48) & 65535]
                    value = (head >> (64 - step)) & mask
                    pos += step
                    last[channel] += value if value >= bias else value - mask
                    if not -1024 <= last[channel] <= 1024:
                        raise ValueError('invalid DC predictor')
                    if keep:
                        seq = [last[channel]] + [0] * 63
                        blocks.append(seq)
                    j = 1
                    while j < 64:
                        head = unpack_from('>Q', body, pos >> 3)[0] << (pos & 7)
                        step, advance, n, bias, mask = ac[(head >> 48) & 65535]
                        pos += step
                        if advance == 65:
                            break
                        j += advance
                        if j > 64:
                            raise ValueError('bad AC run')
                        if keep and n:
                            value = (head >> (64 - step)) & mask
                            seq[j - 1] = value if value >= bias else value - mask
        except (TypeError, IndexError, OverflowError) as exc:
            raise ValueError('invalid Huffman symbol') from exc
        except Exception as exc:
            if pos > bits:
                raise ValueError('truncated scan') from exc
            raise
        pad = bits - pos
        check(0 <= pad <= 7, 'wrong scan length')
        check((body[-9] & ((1 << pad) - 1)) == ((1 << pad) - 1), 'incorrect entropy padding')
        return np.asarray(out, dtype=np.int16)[:, :, UNZIG].reshape((-1, 4, 8, 8))

    def repack(self, coeff):
        """Re-emit a complete thumbnail scan from its independently decoded symbols."""
        check(coeff.shape == (self.width * self.height // 128, 4, 8, 8), 'incomplete frame')
        result = bytearray()
        code = bits = 0

        def emit(token):
            nonlocal code, bits
            v, n = token
            code = (code << n) | v
            bits += n
            while bits >= 8:
                bits -= 8
                b = code >> bits
                result.append(b)
                if b == 255:
                    result.append(0)
                code &= (1 << bits) - 1

        def signed(value, run, table):
            n = abs(value).bit_length()
            emit(table[(run << 4) | n])
            if n:
                emit((value if value > 0 else value + (1 << n) - 1, n))

        last = [0, 0, 0]
        for row in coeff.reshape((-1, 4, 64))[:, :, ZIG].tolist():
            for seq, (c, dc, ac) in zip(row, self.books):
                signed(seq[0] - last[c], 0, dc[1])
                last[c] = seq[0]
                run = 0
                for value in seq[1:]:
                    if value:
                        while run >= 16:
                            emit(ac[1][240])
                            run -= 16
                        signed(value, run, ac[1])
                        run = 0
                    else:
                        run += 1
                if run:
                    emit(ac[1][0])
        if bits:
            emit(((1 << (8 - bits)) - 1, 8 - bits))
        return bytes(result)


def app_bytes(jpeg):
    """Leading APPn segments including marker and length. SOI is excluded."""
    check(jpeg.startswith(b'\xff\xd8'), 'no SOI')
    i = 2
    while i + 4 <= len(jpeg):
        check(jpeg[i] == 255, 'bad APP marker')
        if not 0xe0 <= jpeg[i + 1] <= 0xef:
            break
        n = unpack_from('>H', jpeg, i + 2)[0]
        check(n >= 2 and i + 2 + n <= len(jpeg), 'invalid APP size')
        i += n + 2
    return i - 2


def parse(jpeg, dimensions):
    check(type(jpeg) is bytes and 600 <= len(jpeg) <= 64 * 2**20 and
          jpeg[:2] == b'\xff\xd8' and jpeg[-2:] == b'\xff\xd9', 'invalid SOI/EOI or size')
    i = 2
    ids, qt, ht = [], {}, {}
    while i + 4 < len(jpeg):
        start, mark, n = unpack_from('>BBH', jpeg, i)
        check(start == 255 and n >= 2 and i + n + 2 <= len(jpeg) - 2, 'bad marker size')
        b = jpeg[i + 4:i + n + 2]
        i += n + 2
        if mark == 0xc0:
            check(not ids and len(b) == 15 and b[0] == 8 and b[5] == 3, 'bad SOF0')
            height, width = unpack_from('>HH', b, 1)
            check((width, height) == dimensions and 0 < width <= 5184 and 0 < height <= 3456
                  and not width % 16 and not height % 8, 'unexpected JPEG dimensions')
            ids = [tuple(b[k:k + 3]) for k in (6, 9, 12)]
            check([e[:2] for e in ids] == [(1, 33), (2, 17), (3, 17)], 'expected 4:2:2')
        elif mark == 0xdb:
            check(b and len(b) % 65 == 0, 'bad DQT size')
            while b:
                check(b[0] < 4 and b[0] not in qt and min(b[1:65]), 'bad DQT')
                qt[b[0]] = list(b[1:65])
                b = b[65:]
        elif mark == 0xc4:
            check(b, 'empty DHT')
            while b:
                check(b[0] in (0, 1, 16, 17) and b[0] not in ht, 'bad DHT id')
                end = 17 + sum(b[1:17])
                ht[b[0]] = huffman(b[1:17], b[17:end], b[0] >= 16)
                b = b[end:]
        elif mark == 0xda:
            check(ids and len(b) == 10 and b[0] == 3 and b[-3:] == b'\0?\0'
                  and b[1:7:2] == b'\1\2\3', 'bad SOS')
            books, weights = [], []
            for c in (0, 0, 1, 2):
                key = b[2 + c * 2]
                dc, ac = key >> 4, 16 + (key & 15)
                check(dc in (0, 1) and dc in ht and ac in ht and ids[c][2] in qt, 'missing table')
                books.append((c, ht[dc], ht[ac]))
                weights.append(qt[ids[c][2]])
            tables = np.asarray(weights, dtype=float)[:, UNZIG].reshape((4, 8, 8))
            return Frame(width, height, jpeg[:i], jpeg[i:-2], tables, books)
        elif mark == 0xdd:
            check(b == bytes(2), 'restart markers not supported')
        else:
            check(0xe0 <= mark <= 0xef or mark == 0xfe, 'unsupported JPEG marker')
    raise ValueError('missing baseline scan')
