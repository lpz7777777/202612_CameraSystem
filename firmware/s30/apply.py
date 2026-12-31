"""Apply S30 only to a fresh, assembled S29.2 source tree."""
from pathlib import Path
import shutil

root=Path(__file__).resolve().parent
src=Path('src')
assert Path('platform/700D.115/internals.h').is_file()
assert not (src/'s30_pages.inc').exists()
def edit(name,old,new):
    f=src/name
    s=f.read_text()
    if s.count(old)!=1:
        raise ValueError((name,old))
    f.write_text(s.replace(old,new))

def before(name,anchor,content):
    edit(name,anchor,content+'\n'+anchor)

shutil.copyfile(root/'pages.inc',src/'s30_pages.inc')
lab='lab.inc'
edit(lab,'int error,borrowed,measure;','int error,borrowed,measure,separate;')
before(lab,'/* Re-open the completed, closed file.', '#include "s30_pages.inc"')
s=(src/lab).read_text()
edit(lab,s[s.index('    for (io.capacity='):s.index('    lab_diag.mode|=io.borrowed;')],
     '    if (!s30_take(&io)) {if (lab_abort(j->token)) status=8;goto done;}\n')
edit(lab,'lab_arena_drop(&stream);free(io.dma);io.dma=0;', 'lab_arena_drop(&stream);s30_drop(&io);')
edit(lab,'free(io.dma);lab_arena_drop(&stream);','s30_drop(&io);lab_arena_drop(&stream);')
edit(lab,'    unsigned row=0,last_notice=0;','    unsigned last_notice=0;')
before(lab,'    int status=6,created=0;','    unsigned row=0,attempt_ms=get_ms_clock(),attempt_wait=lab_diag.wait;')
before(lab,'    if (status==LAB_PLAY_REOPEN && !io.error)', '''    if (status==LAB_PLAY_REOPEN || status==LAB_REOPEN)
    {
        unsigned elapsed=(unsigned)get_ms_clock()-attempt_ms,paused=lab_diag.wait-attempt_wait;
        lab_diag.jp_discard+=row;
        if (elapsed>paused) lab_diag.jp_redo_ms+=elapsed-paused;
    }''')
before(lab,'    int r=write ? FIO_WriteFile(io->out,block,n):FIO_ReadFile(io->in,block,n);',
       '    if (io->measure) {if (write) ++lab_diag.jp_writes;else ++lab_diag.jp_reads;}')
before(lab,'        if (lab_abort(io->token) || FIO_ReadFile(f,io->dma,n)!=n) break;',
       '        ++lab_diag.jp_checks;')
edit('lab_errors.inc','} lab_diag;', '''    unsigned cr_stop,cr_pages,cr_trimmed,cr_reclaim,cr_free,cr_region,cr_build_runs,cr_verify_runs;
    unsigned jp_layout,jp_denied,jp_free,jp_region,jp_reads,jp_writes,jp_checks,jp_discard,jp_redo_ms;
} lab_diag;''')
edit('rt_log.inc','" latency=%d', '''" jp30=%d/%d/%d/%d/%d/%d/%d/%d/%d cr30=%d/%d/%d/%d/%d/%d/%d/%d"
        " latency=%d''')
before('rt_log.inc','        nd,dial,nh,half,studio_rt_live_bytes,studio_rt_peak,studio_rt_spare_bytes,studio_rt_photo_peak(),',
       '''        lab_diag.jp_layout,lab_diag.jp_denied,lab_diag.jp_free,lab_diag.jp_region,
        lab_diag.jp_reads,lab_diag.jp_writes,lab_diag.jp_checks,lab_diag.jp_discard,lab_diag.jp_redo_ms,
        lab_diag.cr_stop,lab_diag.cr_pages,lab_diag.cr_trimmed,lab_diag.cr_reclaim,
        lab_diag.cr_free,lab_diag.cr_region,lab_diag.cr_build_runs,lab_diag.cr_verify_runs,''')
edit('rt_log.inc','    if (pos+896>=cap) return end;', '    if (pos+1016>=cap) {line[0]=0;return end;}')
before('rt_log.inc','    for (unsigned i=0;i<keep && pos+44<cap;i++)',
       '    if (pos+2>=cap) {line[0]=0;return end;}')
before('lab_errors.inc','    FILE *fp=exists?FIO_OpenFile(path,O_RDWR|O_SYNC):lab_create_new(path);',
       '    if (!line[0]) return;')
edit('pending.inc','r->engine!=LAB_CODEC_HASH &&','r->engine!=LAB_CODEC_HASH && r->engine!=1023491073u &&')

# Preserve heap headroom on the 700D. Use the existing boot allocation
# for volatile Studio-only records. No exported arrays change ABI.
tables=[]
decl=[]
def relocate(file,definition,field,macro):
    edit(file,definition,'#define '+macro+' (studio_tables->'+macro+')')
    tables.append('    '+field+';')

before(lab,'#include "events.inc"','#include "studio_ram.h"')
for file,tag in [('events.inc','rt_sample'),('lab_shot.inc','lab_mark')]:
    old=next(x for x in (src/file).read_text().splitlines() if x.startswith('struct '+tag+' {'))
    decl.append(old)
    edit(file,old,'')
relocate('events.inc','static volatile struct rt_sample rt_samples[ST_TRACE_COUNT];',
         'volatile struct rt_sample rt_samples[64]', 'rt_samples')
before('events.inc','    unsigned now=get_ms_clock();','    if (!studio_tables) return;')
relocate('lab_shot.inc','static volatile struct lab_mark lab_marks[LAB_QSIZE];',
         'volatile struct lab_mark lab_marks[32]', 'lab_marks')
before('lab_shot.inc','    volatile struct lab_mark *m=&lab_marks[number%LAB_QSIZE];',
       '    if (!studio_tables) return;')
relocate('pending.inc','static unsigned q_generation[Q_SLOTS];','unsigned q_generation[64]','q_generation')
state='''struct q_state {
    volatile unsigned due;
    unsigned char tries,review;
}'''
decl.append(state+';')
relocate('pending.inc','static '+state+' q_states[Q_SLOTS];','struct q_state q_states[64]','q_states')
before('studio_ram.h','struct studio_tables {','\n'.join(decl))
before('studio_ram.h','    char map[720];','\n'.join(tables))
before('pending.inc','static unsigned q_recipe(unsigned id)', '''_Static_assert(COUNT(q_states)==Q_SLOTS && COUNT(q_generation)==Q_SLOTS,"slot tables");
_Static_assert(COUNT(rt_samples)==ST_TRACE_COUNT && COUNT(lab_marks)==LAB_QSIZE,"event tables");''')
ptp=src/'studio_link.inc'
assert ptp.read_text().count('S29.2')==2
ptp.write_text(ptp.read_text().replace('S29.2','S30'))
name=ptp.name
before(name,'static unsigned sl_mode(unsigned now)',(root/'remember.inc').read_text())
edit(name,'if (mode && now-sl_since>=SL_LEASE_MS)','if (mode && !sl_keep && now-sl_since>=SL_LEASE_MS)')
edit(name,'if (!sl_claim()) { sl_disable();return; }','if (!sl_claim()) { sl_forget();return; }')
edit(name,'if (mode==2 || lab_stopping()) sl_disable();','if (sl_keep || mode==2 || lab_stopping()) sl_forget();')
edit(name,'''        unsigned key=cli();
        sl_since=now;
        sl_epoch=(sl_epoch+now+1u)&0x7fffffffu;
        if (!sl_epoch) sl_epoch=1;
        sl_access=mode+1;
        sei(key);''','        sl_set_mode(mode+1,now);')
edit(name,'mode==2?"Upload":mode?"Read":"OFF"',
     'mode==2?(sl_keep?"Upload+":"Upload"):mode?(sl_keep?"Read+":"Read"):"OFF"')
edit(name,r'\"ttl\":%d,',r'\"ttl\":%d,\"persistent\":%d,')
edit(name,'(SL_LEASE_MS-(now-sl_since)+999)/1000,','sl_keep?0:(SL_LEASE_MS-(now-sl_since)+999)/1000,!!sl_keep,')
anchor='menu_add("Debug", sl_update_menu, COUNT(sl_update_menu));'
edit('menu.c',anchor,anchor+'\n    menu_add("Debug", sl_persistent_menu, COUNT(sl_persistent_menu));')
edit('init.c','    config_load();','    config_load();\n    extern void studio_link_boot(void);\n    studio_link_boot();')
