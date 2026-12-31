"""Offline diagnostics for repeated and incomplete S35 grids."""
import unittest
import repeat
from test_compare import fixture

def sample():
    f=fixture()
    f.update(flags=63,fail=0,tick=[3,15,29])
    f['yuv'][128:]=f['yuv'][:128]
    return f

class TestRepeat(unittest.TestCase):
    def test_independent_halves(self):
        d=repeat.check(sample())
        self.assertFalse(d['repeated_upper'])
        self.assertTrue(d['half_layout_supported'])
        self.assertFalse(d['acceleration_qualified'])
    def test_duplicate(self):
        f=sample()
        f['yuv'][64:128]=f['yuv'][:64]
        d=repeat.check(f)
        self.assertTrue(d['prediction_met'])
        self.assertFalse(d['half_layout_supported'])
        self.assertFalse(d['acceleration_qualified'])
    def test_ambiguous(self):
        f=sample()
        f['yuv'][64:128]=f['yuv'][:64]
        f['ref'][0][64:]=f['ref'][0][:64]
        self.assertFalse(repeat.check(f)['repeated_upper'])
    def test_invalid_window(self):
        for mod in [dict(tick=[1,1,7]),dict(mask=[0,255,255]),dict(fail=32),
                    dict(flags=27),dict(refmask=[65535,0])]:
            self.assertFalse(repeat.check(dict(sample(),**mod))['valid'])

if __name__=='__main__':unittest.main()
