"""Run the inherited USB tests and the S35.1 first-pass gate on a mock host.
WSL only. No real camera, SDK, USB, or physical media access.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

assert __debug__
BASE = Path(__file__).resolve().parent
OLD = BASE.parents[1]/'s35/host'
host = OLD/'test.py'
code = host.read_text().split("if __name__=='__main__':")[0]

def replace(text, a, b):
    assert text.count(a)==1, a
    return text.replace(a,b)

# Preserve the fixtures, sanitizers, headers and tests from S35. Source
# provenance is rechecked against the generated patched files below.
code = replace(code, 'ml700d-work/s35.path', 'ml700d-work/s35a.path')
code = replace(code, "s['build']=='S35'", "s['build']=='S35.1'")
code = replace(code, "PASS S35 status", "PASS S35.1 status")
code = replace(code, 'assert (HERE.parent/name).read_text() in (SRC/file).read_text(),name',
               'assert (expected/file).read_bytes()==(SRC/file).read_bytes(),name')
fixture = {'__file__':str(host), '__name__':'mock35a'}
exec(compile(code,str(host),'exec'),fixture)
src = fixture['SRC']
with tempfile.TemporaryDirectory(prefix='pass35a-') as work:
    expected = Path(work)/'src'
    expected.mkdir()
    for a,b in [('watch.inc','d5_watch.inc'),('heap.inc','h33.inc'),('storage.h','s35_storage.h')]:
        (expected/b).write_bytes((OLD.parent/'probe'/a).read_bytes())
    for name in ['studio_link.inc','lab.inc']:
        data = (src/name).read_text()
        if name=='studio_link.inc':
            assert data.count('S35.1')==2
            data = data.replace('S35.1','S35')
        else:
            data = replace(data,'if (h33_armed && studio_tables && p35.seq==h33_armed && w==5184',
                           'if (h33_armed && w==5184')
        (expected/name).write_text(data)
    subprocess.run([sys.executable,'-B',BASE.parent/'apply.py'],cwd=work,check=True)
    fixture['expected']=expected
    fixture['check_source']()
    for name in ['studio_link.inc','lab.inc']:
        assert (expected/name).read_bytes()==(src/name).read_bytes()

mock = 'static unsigned flip_read, addr_reads;\n'+(OLD/'mock.inc').read_text()
mock = replace(mock,'static unsigned shamem_read(unsigned r){','''static unsigned shamem_read(unsigned r){
    if (r==0xc0f26c08 && ++addr_reads==flip_read) return mock_addr+4096u;''')
source = mock + fixture['fixture']()
exercise = (fixture['PRIOR']/'exercise.c').read_text()
exercise = replace(exercise,'ASK(7,10,0,0,SL_INVALID);','ASK(7,12,0,0,SL_INVALID);')
prior = (OLD/'handoff.inc').read_text()
cut = prior.index('    for(unsigned y=0;y<=3456;y++)')
end = prior.index('    mock_dec=1;',cut)
prior = prior[:cut] + (BASE/'window_tests.inc').read_text() + prior[end:]
prior = replace(prior, 'clock_ms+=12000;timer_rc=1;queue(11);',
                'st35.pending=1;st35.active_tick=333;clock_ms+=12000;timer_rc=1;queue(11);')
prior = replace(prior,'assert(!d5_active && d5.reason==4);',
                'assert(!d5_active && d5.reason==4 && !st35.pending && !st35.active_tick);')
fixture['run_fixture'](source+exercise.split('static void controls(void)')[0]+prior,
                       'S35.1 Canon SDK handoff only, S35.1 active-source tests')
fixture['run_fixture'](source+exercise,'S30.2 mock backward compatibility')
print('PASS ASan + UBSan, no hardware calls')
