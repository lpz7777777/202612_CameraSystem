"""S8 700D dial. Offline, deterministic indexed sprites for the A dashboard.
SPDX-License-Identifier: GPL-2.0-or-later
"""
from functools import lru_cache
from pathlib import Path
import numpy as np

SIZE = 260
SUB = 3
BLACK, WHITE, ORANGE = 2, 1, 19
GRAY = np.array([0, 9, 18, *np.rint(np.linspace(24, 230, 40)), 235])
GRAY_IDS = np.array([BLACK, *range(38, 80), WHITE], dtype=np.uint8)


def _bell(x):
    return np.exp(-x*x)


def _down(a):
    return a.reshape(SIZE, SUB, SIZE, SUB).mean(axis=(1, 3))


@lru_cache(maxsize=1)
def _housing():
    """Brushed steel and stepped annular grooves under two soft lights."""
    v = (np.arange(SIZE * SUB, dtype=np.float32)+.5)/SUB - SIZE/2
    x, y = v[None, :], v[:, None]
    r = np.hypot(x, y)
    a = np.arctan2(x, -y)
    # Main broad highlights near 10 and 1 o'clock and rim light near 5.
    key = _bell(np.sin((a+1.02)*.5)*6)
    fill = _bell(np.sin((a-.31)*.5)*4)
    rim = _bell(np.sin((a-2.36)*.5)*6)
    steel = (.12 + 1.07*key + .88*fill + .84*rim
             + .26*_bell(np.sin((a+2.7)*.5)*6))
    gloss = .1 + .73*key + .68*fill + .78*rim + .2*np.cos(a*4)**8
    groove = np.cos(r*3.95)
    bright = np.interp(r,
        [104.2, 104.9, 105.4, 106.1, 114, 116, 117.2, 117.7, 118.2, 119.4,
         119.9, 120.3, 120.9, 121.6, 122, 122.5, 123.3, 123.6, 124.4,
         125, 127.5, 128.4, 129.0, 129.6, 130],
        [5, 4, 28, 11, 26, 18, 5, 5, 140, 16, 57, 5, 5, 185, 40, 22,
         195, 98, 72, 80, 118, 122, 235, 18, 0]).astype(np.float32)
    # Concentric fine lines are specular relief, not random noise.
    light = np.where(r < 117.3, .57+steel, .22+steel)
    metal = bright*light + groove*np.where(r<117.3, 5., 12.)*gloss
    metal += _bell((r-128.9)/.43)*55 + _bell((r-121.9)/.27)*51
    metal = np.where(r < 129.8, np.maximum(6, metal), 0)
    ticks = (np.minimum(abs(x),abs(y))<1) & (r>=107) & (r<119)
    return r, a, metal.astype(np.float32), ticks


def make_iris(index):
    """Index 0 is wide open, 10 stopped down; 720x480 LCD palette indices."""
    if not 0 <= index <= 10:
        raise ValueError('expected an aperture index from 0 to 10')
    r, a, metal, ticks = _housing()
    step = index / 10.
    # A seam follows the curved edge of each blade from a tangent at the
    # throat. Closing the iris rotates the throat and increases the overlap.
    opening = 82 - 58*step**.90
    phase = np.deg2rad(-24 + 22*step)
    sweep = (.8-.17*step)*np.arccos(np.minimum(1, opening/r))
    u = ((a-phase-sweep)/(np.pi/4)) % 1
    throat = opening*(1+.014*np.sin(4*(a-phase))**2)
    incidence = .85 + .17*np.cos(2*(a-.12)) + .07*np.cos(a)
    falloff = (1 - .79*_bell((r-104.5)/10))
    edge = _bell((u-.007)*112)
    sheen = (1-u)**1.18
    blade = (24 + 84*sheen + 151*edge) * incidence * falloff
    blade += 28 * _bell((r-throat-.4)/.47) * incidence
    blade = np.where(r < throat, 0, blade)
    # Keep light off the f-stop numerals even when closed down.
    blade *= 1 - .79*_bell((r/61)**3)
    luminosity = np.where(r<104.6, blade, metal)
    dial = np.mod(a, np.pi*2)
    arc = (dial>.07) & (dial < np.deg2rad(37+22*index))
    luminosity += 30*_bell((r-116)/3.8)*arc
    luminosity[ticks] = 235
    # Resolve edge coverage at 3x before mapping to the LCD's gray levels.
    result = GRAY_IDS[np.searchsorted((GRAY[1:]+GRAY[:-1])/2, _down(luminosity))]
    result[_down(arc & ~ticks & (abs(r-116.1)<1.25)) >= .42] = ORANGE
    return result


if __name__ == '__main__':
    from PIL import Image
    out = Path(__file__).resolve().parents[1] / 'build/s8-art'
    out.mkdir(parents=True, exist_ok=True)
    colors = np.zeros((256, 3), np.uint8)
    colors[GRAY_IDS] = GRAY[:, None]
    colors[ORANGE] = (243, 114, 0)
    samples = []
    for index in range(11):
        frame = make_iris(index)
        assert frame.shape == (260,260) and frame.dtype==np.uint8
        assert frame[0,0] == frame[0,-1] == frame[-1,0] == frame[-1,-1] == BLACK
        assert frame[129,129] == BLACK
        samples.append(colors[frame])
    Image.fromarray(np.hstack(samples[::2][:3])).save(out/'iris-start.png')
    Image.fromarray(np.hstack(samples[6::2])).save(out/'iris-end.png')
