"""700D: inspect the local release + real, archived USB timings. Offline only."""
import hashlib
import json
from pathlib import Path
import statistics as st
import sys

here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path.insert(0,str(root/'tools'))
from s28_log import parse

def sample():
    timing=json.loads((root/'private/organization/s29b-field/timing.json').read_text())
    log=(root/timing['source']/'ML/FILM/S28.LOG').read_bytes()
    assert hashlib.sha256(log).hexdigest()==timing['sha256']
    added=[parse(s) for s in log[timing['previous_bytes']:].decode('ascii').splitlines() if s.strip()]
    assert len(added)==15 and all(x['code']=='E00' and x['film']==2 for x in added)
    assert [x['job'] for x in added]==[r['job'] for r in timing['added']]
    return added

def inspect_release():
    files={r[66:]:r[:64] for r in (root/'firmware/s30/release.sha256').read_text().splitlines()}
    def checked(name):
        b=(root/'build/700D.115-s30'/name).read_bytes()
        assert hashlib.sha256(b).hexdigest()==files[name]
        return b
    symbols={line.split()[1] for line in checked('ML/modules/700D_115.sym').decode().splitlines() if len(line.split())==2}
    wanted=['edmac_memcpy_res_lock','edmac_memcpy_res_unlock','edmac_memcpy_start',
            'edmac_memcpy_finish','edmac_get_state','edmac_get_connection','edmac_get_pointer']
    assert all(s in symbols for s in wanted)
    return dict(exports=wanted,module_bytes=len(checked('ML/modules/edmac.mo')),
                jpeg_named_exports=sorted(s for s in symbols if 'jpeg' in s.lower() or 'jpcore' in s.lower()))

def report(rows):
    def mean(f):
        return round(st.mean(f(r) for r in rows),3)
    # Replay byte volumes, not timings. Page rounding assumes a single
    # continuous pass. Never include the CR2 in-place overlapping slide.
    def calls(r,kib):
        size=kib*1024
        return sum((r[field]+size-1)//size for field in ('rd','wr','wr'))
    def residual(r):
        return sum(r['crpart'].values())-sum(v for k,v in r['crio'].items() if k.endswith('_us'))/1000
    assert min(residual(r) for r in rows)>=0
    return dict(n=len(rows),mean_active_ms=mean(lambda r:r['active_ms']),
        mean_jpeg_fio_ms=mean(lambda r:sum(r['tus'].values())/1000),
        mean_jpeg_read_bytes=mean(lambda r:r['rd']),mean_jpeg_write_bytes=mean(lambda r:r['wr']),
        mean_cr2_shifted_bytes=mean(lambda r:r['passio']['shifted_bytes']),
        mean_cr2_ms=mean(lambda r:sum(r['crpart'].values())),
        mean_cr2_non_fio_residual_ms=mean(residual),
        nominal_jpeg_file_calls={str(k):sum(calls(r,k) for r in rows) for k in (32,56,64)},
        whole_output_blocks_per_photo=mean(lambda r:r['wr']//8192),
        # A deliberately generous upper budget for replacing output memcpy.
        # Ignore cache maintenance, DMA time, ownership, and tail bytes.
        possible_output_copy_ms_if_zero_cost={str(mib):mean(lambda r:r['wr']/1048576*1000/mib)
                                             for mib in (10,25,50,100)},
        overhead_ms_for_whole_output_blocks={str(us):mean(lambda r:(r['wr']//8192)*us/1000)
                                              for us in (10,50,100,250)})

if __name__=='__main__':
    rows=sample()
    d=dict(exports=inspect_release(),all=report(rows),
           single_pass=report([x for x in rows if not x['reopen'] and not x['tries']]))
    output=json.dumps(d,indent=2)+'\n'
    (here/'copy_budget.json').write_text(output,encoding='utf8')
    print(output,end='')
