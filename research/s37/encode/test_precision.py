# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent interval boundaries, quantizer and held-out evidence checks."""
import json
from pathlib import Path
import unittest

import numpy as np

import match
import precision


class Quantization(unittest.TestCase):
    def test_closed_endpoints(self):
        # Every 8-bit positive quantizer, with zero, signs, ties and neighborhoods.
        q = np.arange(1, 256, dtype=np.int32)[None, :]
        y = np.arange(-1024, 1025, dtype=np.int32)[:, None]
        lo, hi = precision.limits(y, q)
        self.assertTrue(np.all(lo <= hi))
        self.assertTrue(np.array_equal(lo, -hi[::-1]))
        self.assertTrue(np.array_equal(hi[:-1] + 1, lo[1:]))
        for d, expected in ((lo, y), (hi, y), (lo - 1, y - 1), (hi + 1, y + 1)):
            self.assertTrue(np.all(match.nearest(d / q) == expected))

    def test_impossible_pair(self):
        x = np.zeros((1, 4, 8, 8))
        a = x.astype(np.int32)
        b = a.copy()
        b[0, 1, 1, 1] = 2
        q = np.ones(a.shape[1:], dtype=np.int32)
        s = precision.paired(x, [(a, q), (b, 5 * q)])
        self.assertEqual(s['compatible'], 255)
        self.assertEqual(s['contradictory'], 1)
        self.assertEqual(s['unique_solution'], 255)

    def test_field(self):
        root = Path(__file__).resolve().parents[3] / 'private'
        report = root / 'organization/s37-tests/encode'
        for n, folder in [(3237, '20261223-005546-423184'), (3239, '20261223-005859-652135')]:
            stored = json.loads((report / f'{n}.json').read_text('utf-8'))
            actual = precision.run(root / 'studio-link/samples' / folder)
            self.assertEqual(actual, json.loads((report / f'precision{n}.json').read_text('utf-8')))
            self.assertTrue(stored['all_five_lengths_match'] and stored['both_sample_sets_supported'])
            self.assertTrue(stored['jpeg_thumb_matches_cr2'] and stored['prior_sample_words']['all_equal'])
            self.assertEqual(actual['integer_intersection']['contradictory'], 0)
            for k in ('external', 'embedded'):
                original = actual[k]['conventional']
                integer = actual[k]['integer']
                self.assertEqual(actual[k]['jpeg_sha256'], stored[k]['jpeg_sha256'])
                self.assertEqual(actual[k]['table_sha256'], stored[k]['table_sha256'])
                self.assertEqual(original['exact'], stored[k]['overall']['exact'])
                self.assertEqual(original['within_one'], original['n'])
                self.assertEqual(integer['dc_exact'], integer['dc_total'])
                self.assertGreater(integer['exact'], original['exact'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
