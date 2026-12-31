"""Run the inherited USB tests and the S36.1 first-pass gate on a mock host.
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
code = replace(code, 'ml700d-work/s35.path', 'ml700d-work/s36a.path')
code = replace(code, "s['build']=='S35'", "s['build']=='S36.1'")
code = replace(code, "PASS S35 status", "PASS S36.1 status")
code = replace(code, 'assert (HERE.parent/name).read_text() in (SRC/file).read_text(),name',
               'assert (expected/file).read_bytes()==(SRC/file).read_bytes(),name')
code = replace(code,'len(fields)==37','len(fields)==38')
fixture = {'__file__':str(host), '__name__':'mock36'}
exec(compile(code,str(host),'exec'),fixture)
src = fixture['SRC']
with tempfile.TemporaryDirectory(prefix='pass36-') as work:
    expected = Path(work)/'src'
    expected.mkdir()
    old=Path((Path.home()/'ml700d-work/s36.path').read_text().strip())/'src'
    for name in ('d5_watch.inc','h33.inc','s35_storage.h','studio_link.inc','lab.inc','rs_console.inc'):
        (expected/name).write_bytes((old/name).read_bytes())
    subprocess.run([sys.executable,'-B',BASE.parent/'apply.py'],cwd=work,check=True)
    fixture['expected']=expected
    fixture['check_source']()
    for f in expected.iterdir():
        assert f.read_bytes()==(src/f.name).read_bytes(),f.name
mock = 'static unsigned flip_read, addr_reads;\n'+(OLD/'mock.inc').read_text()
mock = replace(mock,'static unsigned shamem_read(unsigned r){','''static unsigned shamem_read(unsigned r){
    if (r==0xc0f26c08 && ++addr_reads==flip_read) return mock_addr+4096u;''')
mock = """
static unsigned waddr,wflag,wdim,wreads,flip_w;
static unsigned fake36[5];
static unsigned mock_ram36(unsigned r){
    if(r>=0x31760 && r<=0x3176c) return fake36[(r-0x31760)/4];
    if(r==0x39a8c+56) return fake36[4];
    return r==0x616f8?wflag:0;
}
""" + replace(mock,'static unsigned shamem_read(unsigned r){',"""
static unsigned shamem_read(unsigned r){
    if (r==0xc0f26608) return ++wreads==flip_w ? waddr+4 : waddr;
    if (r==0xc0f26604 && wflag) return wflag;
    if (r==0xc0f26610 && wdim) return wdim;""")
source = mock + fixture['fixture']()
exercise = (fixture['PRIOR']/'exercise.c').read_text()
exercise = replace(exercise,'ASK(7,10,0,0,SL_INVALID);','ASK(7,12,0,0,SL_INVALID);')
prior = (OLD/'handoff.inc').read_text()
cut = prior.index('    for(unsigned y=0;y<=3456;y++)')
end = prior.index('    mock_dec=1;',cut)
window = (OLD.parent.parent/'s35a/host/window_tests.inc').read_text()
window = replace(window,'    #undef BEGIN',(BASE.parent.parent/'s36/host/segments_test.inc').read_text()+'    #undef BEGIN')
window = replace(window,'    #undef BEGIN',(BASE/'warm.inc').read_text()+'    #undef BEGIN')
prior = prior[:cut] + window + prior[end:]
prior = replace(prior, 'clock_ms+=12000;timer_rc=1;queue(11);',
                'st35.pending=1;st35.active_tick=333;clock_ms+=12000;timer_rc=1;queue(11);')
prior = replace(prior,'assert(!d5_active && d5.reason==4);',
                'assert(!d5_active && d5.reason==4 && !st35.pending && !st35.active_tick);')
fixture['run_fixture'](source+exercise.split('static void controls(void)')[0]+prior,
                       'S36.1 Canon SDK handoff only, S36.1 active-source tests')
fixture['run_fixture'](source+exercise,'S30.2 mock backward compatibility')
print('PASS ASan + UBSan, no hardware calls')
