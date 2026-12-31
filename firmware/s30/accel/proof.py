"""Integer bounds on 8-bit ISLOW and the exact signed ARM quantization step."""
from pathlib import Path
import subprocess
import re
import sys

if not __debug__: raise RuntimeError('assertions required')
directory=Path(sys.argv[1])
matrix=((8192,8192,8192,8192),(11363,9633,6437,2260),
        (10703,4433,4433,10703),(9633,2259,11362,6436),
        (8192,8192,8192,8192),(6437,11362,2261,9633),
        (4433,10704,10704,4433),(2260,6436,9633,11363))
peak=0
for i,row in enumerate(matrix):
    # Horizontal signed bound after IJG level shift on DC.
    assert (255*sum(row)+1024)>>11 <= 4096
    assert 2*max(row)<32768
    # Each odd coefficient operates on four differences of +/-4096.
    # AC2 and AC6 operate on two differences of sums, each <=16384.
    v=2*8192*sum(row)+32768
    assert v < 2**31
    peak=max(peak,v>>16)
assert peak<32768 and ((-peak*(0xffffffff//8+2))>>16)>-(1<<31)
assert ((peak*(0xffffffff//8+2))>>16)+32768 < 1<<31
def test(x,q):
    d=0xffffffff//q+2
    mul=x*d
    # SMULL, bit31 add and signed low-halfword output.
    old=(mul>>32)+((mul>>31)&1)
    new=((mul>>16)+32768)>>16
    assert old==new and -32768<=new<32768
for scale in (8,16):
    for q in range(1,65536):
        for x in (-peak,peak,-1,0,1):
            test(x,scale*q)
    for q in (1,2,3,4,5,7,8,11,32,67,255,65535):
        for x in range(-peak,peak+1):
            test(x,scale*q)
dump=subprocess.check_output(['arm-none-eabi-objdump','-d',directory/'jstream.merged'],text=True)
func=dump.split('<s28_fused>:',1)[1].split('\n\n',1)[0]
assert len(re.findall(r'\bsmlawt\b',func))==48
assert len(re.findall(r'\bsmlawb\b',func))==16
assert 'smull' not in func
print('PASS signed 8-bit ISLOW bounds',peak,'65535 quantizers, 16 SMLAWB, 48 SMLAWT, no long multiply in FDCT')
