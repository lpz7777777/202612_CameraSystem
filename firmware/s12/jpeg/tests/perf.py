#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real, private 700D file. No JPEG is ever written by this test."""
from pathlib import Path
import sys
import ctypes as ct
import unicorn as u

sys.path.insert(0, '../../s11/jpeg/tests')
from arm import Arm

path = Path(sys.argv[1])
photos = Path('../../../private/camera/s11-originals/DCIM')
src = next(iter(sorted(photos.rglob('*.JPG')))).read_bytes()
probe = ct.CDLL(str(path/'count.so'))

def sample(name, size):
    arm = Arm(str(path/(name+'.elf')))
    total = ct.c_uint64()
    hook = ct.c_size_t()
    assert not u.unicorn._uc.uc_hook_add(
        arm.uc._uch, ct.byref(hook), u.UC_HOOK_BLOCK, probe.count,
        ct.cast(ct.byref(total),ct.c_void_p), ct.c_uint64(1),ct.c_uint64(0))
    # The inherited harness inserts the same known test RGB thumbnail
    # into both encodes and verifies the arena canary after every image.
    out = arm.run(src, size, thumb=True)
    assert out and out[-2:]==b'\xff\xd9'
    full, used = total.value, arm.used
    total.value = 0
    preview = arm.run(out, 65536, preview=True)
    assert preview and len(preview)==648*432*3
    print(name, 'instructions', full, 'arena', used,
          'preview instructions', total.value, 'preview arena', arm.used, flush=True)
    return full, out, preview

a,old,prior = sample('s11', 512*1024)
b,new,after = sample('s12', 320*1024)
assert new==old and after==prior and b<a
print('reduction %.2f%%, identical JPEG and preview (%d, %d bytes)' %
      ((a-b)*100/a,len(new),len(after)))
