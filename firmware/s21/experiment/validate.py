#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross-check the generated C implementation with the stock web sweep."""
import pathlib, tempfile, subprocess, json, sys
here=pathlib.Path(__file__).resolve().parent
root=here.parents[2]
audit=root/'private/organization/s20-inspect/engine-audit'

def execute(*args):
    subprocess.run(args,cwd=root,check=True)

with tempfile.TemporaryDirectory() as folder:
    d=pathlib.Path(folder)
    color=d/'test.color.c'
    execute(sys.executable,'-B',here/'../accel/prepare_color.py',d/'test.o')
    execute(sys.executable,'-B',here/'calibrate.py',color)
    code=(audit/'tint.c').read_text()
    code=code.replace('../../../../firmware/s15/color/color.c','test.color.c')
    (d/'tint.c').write_text(code)
    js=(audit/'sweep.cjs').read_text()
    js=js.replace("path.resolve(__dirname,'../../../..')",json.dumps(str(root)))
    (d/'sweep.cjs').write_text(js)
    execute('gcc','-std=gnu99','-O2','-fwrapv','-fno-strict-aliasing',
            '-Ifirmware/s11/color','-Ifirmware/s12/color',d/'tint.c','-o',d/'tint')
    with subprocess.Popen([d/'tint'],stdout=subprocess.PIPE,cwd=root) as proc:
        subprocess.run(['node',d/'sweep.cjs'],stdin=proc.stdout,check=True,cwd=root)
        assert proc.wait()==0
    expected=json.loads((here/'measurements.json').read_text())
    baseline=json.loads((audit/'sweep.json').read_text())['rows']
    actual=json.loads((d/'sweep.json').read_text())['rows']
    assert len(expected)==len(baseline)==len(actual)==10
    for row,old,new in zip(expected,baseline,actual):
        assert row['base']['hist']==old['hist']
        assert row['tangent']['hist']==new['hist']
        assert new['mae']<old['mae'] and new['peak']<=old['peak']
    print('PASS S20 and S21, ten LUTs, all 256³ inputs, C vs unmodified web render')
