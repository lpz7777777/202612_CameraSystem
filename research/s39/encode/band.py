#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Usage in WSL: python3 -B research/s39/encode/band.py 5184x8.uyvy output.jpg"""
from pathlib import Path
import sys, os, hashlib, json, math, subprocess, tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT/'private/organization/s39-tests/encode'
IJG = ROOT/'private/organization/s37-tests/decode/jpeg-10'
LIB = IJG/'.libs/libjpeg.a'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build():
    assert __debug__
    OUT.mkdir(parents=True,exist_ok=True)
    assert sha(LIB)=='f7b049792053b29b482a9feaef13dbd7a3832b6e3cfe2e2c48fbb8606612eec9'
    exe=OUT/'band'
    if exe.exists() and exe.stat().st_mtime_ns > (HERE/'band.c').stat().st_mtime_ns:
        return exe
    with tempfile.TemporaryDirectory(dir=OUT) as t:
        tmp=Path(t)/'band'
        subprocess.run(['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                        '-fsanitize=undefined','-fno-sanitize-recover=all',
                        '-I',IJG,HERE/'band.c',LIB,'-lm','-o',tmp],check=True,
                       env=dict(os.environ,TMPDIR=t),cwd=t)
        os.replace(tmp,exe)
    return exe


def tables_and_markers(jpeg):
    # A second parser over the original marker bytes. Accept combined and
    # separate DQT/DHT segments. Never compare marker packaging alone.
    data=jpeg.read_bytes()
    table,quant={},{}
    i=2
    while i<len(data)-3:
        assert data[i]==255
        n=int.from_bytes(data[i+2:i+4],'big')
        assert n>=2 and i+n+2<=len(data)
        marker=data[i+1]
        body=data[i+4:i+n+2]
        if marker==219:
            assert len(body)%65==0
            for p in range(0,len(body),65):
                k=body[p]
                assert k in (0,1) and k not in quant
                quant[k]=body[p+1:p+65]
        if marker==196:
            p=0
            while p<len(body):
                k=body[p]
                assert k in (0,1,16,17) and k not in table
                end=p+17+sum(body[p+1:p+17])
                assert end<=len(body)
                table[k]=body[p:end]
                p=end
        i+=n+2
        if marker==218:
            break
    assert sorted(quant)==[0,1] and sorted(table)==[0,1,16,17]
    q=quant[0]+quant[1]
    ht=b''.join(table[k] for k in sorted(table))
    return dict(header_bytes=i,dqt_zigzag_sha256=hashlib.sha256(q).hexdigest(),
                dht_normalized_sha256=hashlib.sha256(ht).hexdigest())


def analyze(src, jpeg):
    if src.stat().st_size!=82944 or not 591<jpeg.stat().st_size<524288:
        raise ValueError('Expected an 82,944-byte source and 591 < JPEG size < 524,288')
    out = subprocess.check_output([build(),src.resolve(),jpeg.resolve()],timeout=15,cwd=OUT)
    report = json.loads(out)
    report.update(tables_and_markers(jpeg))
    assert report['header_bytes']+report['scan']+2==report['bytes']
    for name in ('hw_vs_input','hw_vs_q95','hw_vs_ijg_same_dqt','q95_vs_input'):
        for measurement in report[name].values():
            error = measurement['mse']
            measurement['psnr_db']=round(10*math.log10(65025/error),5) if error else None
    report.update(uyvy_sha256=sha(src),jpeg_sha256=sha(jpeg),qtable_sums=[sum(v) for v in report['dqt_natural']],
                  ratio_to_q95=round(report['scan']/report['q95_scan'],7),
                  dht_ijg=bool(report['dht_ijg']),dqt_q95=bool(report['dqt_q95']),dqt_ones=bool(report['dqt_ones']),
                  if_432_identical_scan_bytes=report['scan']*432,
                  if_432_identical_q95_scan_bytes=report['q95_scan']*432)
    return report


if __name__=='__main__':
    if len(sys.argv)!=3:
        sys.exit(__doc__)
    print(json.dumps(analyze(*map(Path,sys.argv[1:])),indent=2))
