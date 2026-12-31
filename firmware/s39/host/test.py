"""Run the inherited USB tests and the S37 first-pass gate on a mock host.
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
code = replace(code, 'ml700d-work/s35.path', 'ml700d-work/s39.path')
code = replace(code, "s['build']=='S35'", "s['build']=='S39'")
code = replace(code, "PASS S35 status", "PASS S39 status")
code = replace(code, 'assert (HERE.parent/name).read_text() in (SRC/file).read_text(),name',
               'assert (expected/file).read_bytes()==(SRC/file).read_bytes(),name')
code = replace(code,'len(fields)==37','len(fields)==38')
code = replace(code, '(SRC/name).read_text().replace', '''(SRC/name).read_text().replace('target("thumb"),always_inline','always_inline').replace''')
code = replace(code, "'s35_storage.h'):", "'s35_storage.h','s38_trial.inc'):")
fixture = {'__file__':str(host), '__name__':'mock36'}
exec(compile(code,str(host),'exec'),fixture)
src = fixture['SRC']
with tempfile.TemporaryDirectory(prefix='pass36-') as work:
    expected = Path(work)/'src'
    expected.mkdir()
    old=Path((Path.home()/'ml700d-work/s36a.path').read_text().strip())/'src'
    for name in ('d5_watch.inc','h33.inc','s35_storage.h','studio_link.inc','lab.inc','rs_console.inc','rs_worker.inc','studio_link_io.inc','cr2_preview.inc','s32_pairs.inc','stream.inc','s31_extra.inc','lab_errors.inc','rt_log.inc'):
        (expected/name).write_bytes((old/name).read_bytes())
    plat='platform/700D.115/internals.h'
    (Path(work)/plat).parent.mkdir(parents=True)
    (Path(work)/plat).write_bytes((old.parent/plat).read_bytes())
    subprocess.run([sys.executable,'-B',BASE.parents[1]/'s37/io/apply.py'],cwd=work,check=True)
    for script in [BASE.parents[1]/'s37/apply.py', BASE.parents[1]/'s37a/apply.py', BASE.parents[1]/'s37a/io/apply.py', BASE.parents[1]/'s38/apply.py', BASE.parents[1]/'s38a/apply.py', BASE.parent/'apply.py']:
        subprocess.run([sys.executable,'-B',script],cwd=work,check=True)
    fixture['expected']=expected
    fixture['check_source']()
    for f in expected.iterdir():
        assert f.read_bytes()==(src/f.name).read_bytes(),f.name
mock = 'static unsigned flip_read, addr_reads;\n'+(OLD/'mock.inc').read_text()
mock = replace(mock,'static unsigned shamem_read(unsigned r){','''static unsigned shamem_read(unsigned r){
    if (r==0xc0f26c08 && ++addr_reads==flip_read) return mock_addr+4096u;''')
mock = """
static unsigned mock_block37(unsigned a){return a;}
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
exercise = replace(exercise,'ASK(7,10,0,0,SL_INVALID);','ASK(7,13,0,0,SL_INVALID);')
prior = (OLD/'handoff.inc').read_text()
cut = prior.index('    for(unsigned y=0;y<=3456;y++)')
end = prior.index('    mock_dec=1;',cut)
window = (OLD.parent.parent/'s35a/host/window_tests.inc').read_text()
window = replace(window,'    #undef BEGIN',(BASE.parent.parent/'s36/host/segments_test.inc').read_text()+'    #undef BEGIN')
window = replace(window,'    #undef BEGIN',(BASE.parent.parent/'s36a/host/warm.inc').read_text()+'    #undef BEGIN')
prior = prior[:cut] + window + prior[end:]
prior = replace(prior, 'clock_ms+=12000;timer_rc=1;queue(11);',
                'st35.pending=1;st35.active_tick=333;clock_ms+=12000;timer_rc=1;queue(11);')
prior = replace(prior,'assert(!d5_active && d5.reason==4);',
                'assert(!d5_active && d5.reason==4 && !st35.pending && !st35.active_tick);')
prior = replace(prior,'    lab_job_serial=h33.serial;', '''    lab_job_serial=h33.serial;
    {
        unsigned n=sizeof(b37);
        ASK(6,S37_ITEM,0,n,PTP_RC_OK);
        ASK(6,S37_ITEM,1,n,SL_BUSY);
        ASK(6,S37_ITEM,0,n-1,SL_BUSY);
        assert(!s37_read(data,0,n,seq+1,sl_epoch,S37_ITEM));
        assert(!s37_read(data,0,n,seq,sl_epoch-1,S37_ITEM));
        h33.file++;
        ASK(6,S37_ITEM,0,n,SL_BUSY);
        h33.file--;
        s37_bind(0,"ML/FILM/BACKUP/100CANON/IMG_0078.JPG",size);
        s37_bind(0,"ML/FILM/BACKUP/100CANON/../_0077.JPG",size);
        assert(!b37.size[0]);
        s37_bind(0,"ML/FILM/BACKUP/100CANON/IMG_0077.JPG",size);
        ASK(6,S37_JPG,0,SL_PACKET,SL_BUSY);
        s37_bind(1,"ML/FILM/BACKUP/100CANON/IMG_0077.CR2",size);
        assert(b37.size[0]==size && b37.size[1]==size);
        strcpy(last_path,st35.path37[0]);
        ASK(6,S37_JPG,0,SL_PACKET,PTP_RC_OK);
        ASK(6,S37_JPG,1,SL_PACKET,SL_BUSY);
        ASK(6,S37_JPG,0xffffc000,SL_PACKET,SL_BUSY);
        ASK(6,S37_JPG,SL_PACKET,SL_PACKET,SL_BUSY);
        failed_read=1; ASK(6,S37_JPG,0,SL_PACKET,SL_BUSY); failed_read=0;
        strcpy(last_path,st35.path37[1]);
        failed_seek=1; ASK(6,S37_CR2,SL_PACKET,size-SL_PACKET,SL_BUSY); failed_seek=0;
        ASK(6,S37_CR2,SL_PACKET,size-SL_PACKET,PTP_RC_OK);
        assert(!opened);
        clock_ms+=300000;
        assert(!s37_ready(seq,sl_epoch));
        clock_ms-=300000;
        printf("PASS S39 bound source checks, partial read, stale sequence, offset and expiry\\n");
    }''')
fixture['run_fixture'](source+exercise.split('static void controls(void)')[0]+prior,
                       'S37 Canon SDK handoff only, S37 active-source tests')
fixture['run_fixture'](source+exercise,'S30.2 mock backward compatibility')
print('PASS ASan + UBSan, no hardware calls')
