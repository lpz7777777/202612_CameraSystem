"""Cross-check ARM-compatible synthetic recordings, not real camera measurements."""
import sys,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import s29_trace as t
def main():
    cases={n:t.decode(Path(n+'.bin').read_bytes()) for n in ['clock','full','mixed','odd']}
    assert not cases['clock']['observations'] and cases['full']['header']['n']==1024
    assert cases['odd']['header']['odd']==4
    d=cases['mixed']; counts=d['counts']
    for path in ('R25/W18','R13/W20'):
        for direction in ('encode','decode'):
            assert counts[path+' both-'+direction]>0
    for item in ('read-decode','write-decode','ambiguous','both-copy'):
        assert counts['R25/W18 '+item]>0
    assert all(z['rd_config_bytes'] in (None,331776) for z in d['observations'])
    assert d['header']['missed']==112 and d['markers'][-1]['ms']==254
    assert all(obs['tick']<=120 for obs in d['observations'])
    print('PASS routing, ambiguous and stale values, single-ended input/output, unstable states, clocks, counter wrap')
    def reject(b):
        try:t.decode(b)
        except ValueError:return
        raise AssertionError("invalid trace passed")
    b=Path('mixed.bin').read_bytes()
    for i in [0,1,127,128,2176,len(b)-1]:reject(b[:i])
    reject(b+b'X')
    for i in range(0,len(b),31):reject(b[:i]+bytes([b[i]^32])+b[i+1:])
    for i,v in [(0,0),(4,77),(12,7),(16,1),(32,0),(36,15001),(40,0),(64,1025),(68,129),
                (128,50000),(2176,8),(2184,128),(2256,0)]:
        w=bytearray(b);struct.pack_into('<I',w,i,v);struct.pack_into('<I',w,124,t.digest(w))
        reject(w)
    print('PASS truncated, padded, corrupted, mismatched clocks, invalid counts and order')
if __name__=='__main__': main()
