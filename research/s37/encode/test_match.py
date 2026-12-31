# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in Windows Python. All fixtures are local or generated in memory."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import evidence
import match
import baseline

SHAPE = (512, 128)
LOCS = [(16 + 48 * (i % 8), i * 8) for i in range(16)]


def samples(loc, blocks):
    data = []
    for (x, y), group in zip(loc, blocks):
        m = np.empty((8, 32), dtype=np.uint8)
        m[:, 1::2] = np.hstack(group[:2])
        m[:, ::4] = group[2] ^ 128
        m[:, 2::4] = group[3] ^ 128
        data.append(dict(x=x, y=y, uyvy=m.tobytes().hex()))
    return dict(file=3200, blocks=data)


def fixture(gray=False, flat=False):
    # IJG 9 may FDCT a 16x8 chroma plane before retaining 8 coefficients.
    # Use column-constant 16x8 Cb/Cr patches so this and pair averaging
    # are equivalent. Full chroma variation is covered in the 3200 test.
    rng = np.random.default_rng(3751)
    w, h = SHAPE
    a = np.zeros((h, w, 3), dtype=np.uint8)
    a[:, :, 0] = 128 if flat else rng.integers(0, 220, (h, w), dtype=np.uint8)
    col = rng.integers(32, 224, (h, w // 16, 2), dtype=np.uint8)
    a[:, :, 1:] = 128 if gray else np.repeat(col, 16, axis=1)
    blocks = []
    for x, y in LOCS:
        v = a[y:y + 8, x:x + 16]
        blocks.append((v[:, :8, 0], v[:, 8:, 0], v[:, ::2, 1], v[:, ::2, 2]))
    b = BytesIO()
    Image.frombytes('YCbCr', SHAPE, a.tobytes()).save(b, 'JPEG', quality=96, subsampling=1)
    return samples(LOCS, blocks), b.getvalue()


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.data, self.frame = fixture()
        target = patch.object(match, 'SIZE', SHAPE)
        target.start()
        self.addCleanup(target.stop)

    def test_positive(self):
        r = match.compare(self.data, self.frame)
        self.assertTrue(r['supported'] and r['nearby_supported'] and r['y_order_supported'])
        self.assertEqual(r['overall']['within_one'], 4096)
        self.assertFalse(r['device_acceleration_qualified'])

    def test_roundtrip(self):
        f = baseline.parse(self.frame, SHAPE)
        all_q = f.coefficients()
        self.assertEqual(f.repack(all_q), f.scan)
        subset = f.coefficients(LOCS[::-1])
        self.assertTrue(np.array_equal(subset, all_q[[y // 8 * 32 + x // 16 for x, y in LOCS[::-1]]]))

    def test_mono(self):
        r = match.compare(*fixture(gray=True))
        self.assertTrue(r['spatial_supported'])
        self.assertFalse(r['chroma_order_supported'] or r['supported'])

    def test_flat(self):
        r = match.compare(*fixture(gray=True, flat=True))
        self.assertFalse(r['supported'] or r['spatial_supported'])

    def test_swapped_halves(self):
        for v in self.data['blocks']:
            v['y'] ^= 64
        r = match.compare(self.data, self.frame)
        self.assertFalse(r['supported'])
        self.assertLess(r['controls']['opposite_half']['mae'], r['overall']['mae'])

    def test_swapped_cbcr(self):
        for v in self.data['blocks']:
            b = bytearray.fromhex(v['uyvy'])
            b[::4], b[2::4] = b[2::4], b[::4]
            v['uyvy'] = b.hex()
        r = match.compare(self.data, self.frame)
        self.assertFalse(r['supported'])
        self.assertLess(r['controls']['swap_cbcr']['mae'], r['overall']['mae'])

    def test_one_corrupt(self):
        self.data['blocks'][5]['uyvy'] = '00' * 256
        r = match.compare(self.data, self.frame)
        self.assertFalse(r['supported'])
        self.assertEqual(np.argmax([v['mae'] for v in r['blocks']]), 5)

    def test_sparse(self):
        self.data['blocks'] = self.data['blocks'][:1]
        r = match.compare(self.data, self.frame)
        self.assertEqual(r['overall']['coefficients'], 256)
        self.assertFalse(r['coverage_sufficient'] or r['supported'])

    def test_bad_payload(self):
        for fix in [dict(uyvy='f' * 510), dict(uyvy='!' * 512), dict(x=31), dict(y=-8),
                    dict(x=True), dict(x=512), self.data['blocks'][2]]:
            with self.subTest(fix=list(fix)):
                v = deepcopy(self.data)
                v['blocks'][0].update(fix)
                with self.assertRaises(ValueError):
                    match.compare(v, self.frame)

    def test_corruption(self):
        for b in [self.frame[:-1], self.frame[:-100] + b'\xff\xd9', self.frame + b'\xff\xd9',
                  self.frame[:-6] + b'\xff\xd0' + self.frame[-4:],
                  self.frame.replace(b'\xff\xc0', b'\xff\xc2', 1),
                  self.frame.replace(b'\xff\xdb\x00\x43', b'\xff\xdb\x00\x00', 1)]:
            with self.assertRaises(ValueError):
                match.compare(self.data, b)


class Field(unittest.TestCase):
    def test_archive(self):
        rows = evidence.historical()
        self.assertEqual(len(rows), 3)
        for r in rows:
            self.assertTrue(r['dcf_trace']['supported'] and r['thumbnail']['consistent'])
            self.assertEqual(r['matches'], [True, True, True, None, True])
            self.assertTrue(r['trace_complete'] and not r['all_five_lengths_match'])

    def test_3200(self):
        # ONLY a simulated R28 stimulus. Not a real field validation.
        root = evidence.ROOT / 'private/organization/s31-tests/pre3200'
        jpeg = (root / 'IMG_3200.JPG').read_bytes()
        raw = (root / 'IMG_3200.CR2').read_bytes()
        spans, _ = evidence.cr2(raw)
        preview, thumb = (raw[slice(*s)] for s in spans[:2])
        self.assertIn(thumb, jpeg[:baseline.app_bytes(jpeg) + 2])
        f = baseline.parse(jpeg, match.SIZE)
        loc = [(320 + 640 * (i % 8), 104 + 216 * i) for i in range(16)]
        q = f.coefficients(loc)
        sim = match.pixels(q, f.qt).astype(np.uint8)
        with Image.open(BytesIO(jpeg)) as image:
            image.draft('YCbCr', match.SIZE)
            for (x, y), sample in zip(loc, sim):
                native = np.array(image.crop((x, y, x + 16, y + 8)))[:, :, 0]
                self.assertLessEqual(np.max(abs(native.astype(int) - np.hstack(sample[:2]))), 1)
        r = match.compare(samples(loc, sim), preview)
        self.assertTrue(r['supported'])
        self.assertEqual(r['overall']['within_one'], 4096)


    def test_mock_link(self):
        # Construct a wholly simulated S37 log in memory, exercising all
        # five joins, while both image files come from real archival data.
        root = evidence.ROOT / 'private/organization/s31-tests/pre3200'
        jpeg = (root / 'IMG_3200.JPG').read_bytes()
        raw = (root / 'IMG_3200.CR2').read_bytes()
        spans, _ = evidence.cr2(raw)
        lengths = [end - start for start, end in spans]
        observed = [lengths[3], len(jpeg) - baseline.app_bytes(jpeg), lengths[1],
                    lengths[0], lengths[1]]
        edge = dict(seq=2, counters=list(enumerate(observed, start=10)), counter_drops=0,
                    summary={'drops': 0}, events=[])
        shared = dict(file=3200, seq=2, serial=1)
        docs = dict(edges=edge, digic=dict(rows=[], header=dict(seq=2, drops=0)),
                    task=dict(task=dict(photo='IMG_3200.JPG', code='E00', rd=len(jpeg))),
                    pixels=dict(**shared, mask=[1, 0], yuv=[0]),
                    blocks=dict(**shared, jpg=len(jpeg), raw=len(raw), mask=1, fail=0))
        data = dict(file=3200, blocks=[dict(x=320, y=104, uyvy='00' * 256)])
        # Pixel arithmetic is tested separately above. Here only linkage and
        # trace identity are under test.
        replies = [dict(table_sha256=str(i), supported=True) for i in range(4)]
        with patch.object(Path, 'is_file', return_value=True), \
             patch.object(evidence, 'read', side_effect=lambda path: docs[path.stem]), \
             patch.object(match, 'compare', side_effect=replies):
            r = evidence.analyze(root, jpeg, raw, data)
            self.assertTrue(r['all_five_lengths_match'] and r['jpeg_thumb_matches_cr2'])
            self.assertTrue(r['prior_sample_words']['all_equal'])
            self.assertFalse(r['dcf_trace']['supported'])
            docs['pixels']['yuv'][0] = 1
            edge['counters'][3] = (13, 112)
            r = evidence.analyze(root, jpeg, raw, data)
            self.assertFalse(r['all_five_lengths_match'] or r['both_sample_sets_supported'])
            docs['blocks']['serial'] += 1
            with self.assertRaises(ValueError):
                evidence.analyze(root, jpeg, raw, data)


if __name__ == '__main__':
    unittest.main(verbosity=2)
