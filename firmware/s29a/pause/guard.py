#!/usr/bin/env python3
"""ASan/UBSan fault injection using the release pause code and S28 RAM FAT fixture."""
from pathlib import Path
import os
import subprocess
import tempfile

root=Path(__file__).resolve().parents[3]
lab=root/'firmware/s29a/overlay/lab'
s28=root/'firmware/s28'
out=root/'private/organization/s29a-tests/pause'
out.mkdir(parents=True,exist_ok=True)
tmp_src=(s28/'test_pending.c').read_text()
source=(lab/'lab.inc').read_text()
pause=(lab/'pause.inc').read_text()
def section(s,a,b):
    assert s.count(a)==s.count(b)==1
    return s[s.index(a):s.index(b,s.index(a)+len(a))]
probe=section(source,'volatile unsigned studio_lab_play_drops','static int lab_retry_sources(')
helpers=section(pause,'static int lab_after_play(', 'static int lab_park(')
main=tmp_src[:tmp_src.index('int main(void)')].replace(
    'item->exists && ticket(path) && !stopping',
    'item->exists && (ticket(path) || !strcmp(path,TMP) || !strcmp(path,CTX)) && !stopping && !wrong_card && !native'
).replace('stage==63 && value','(stage==63 || stage==ST_PLAYBACK) && value').replace(
    'CHECK(commit);return !stopping;', 'CHECK(commit);return !native && !stopping;')
src=r'''
#define ST_PLAYBACK 4
#define TMP "ML/FILM/OUT/01000001.TMP"
#define CTX "ML/FILM/OUT/01000001.CTX"
static unsigned native;
''' + main + r'''
#define PLAY_MODE native
#define GUIMODE_PLAY 1
#define LAB_REOPEN 11
static unsigned CURRENT_GUI_MODE,studio_rt_spare_bytes;
static int lab_failed(unsigned stage,int code){lab_stage=stage;return code;}
static int lab_same_photo(struct lab_request *j){return q_source_ok(j,0);}
static int lab_pause(unsigned token,int commit)
{
    CHECK(commit && lab_paused && lab_wait==2 && !studio_rt_spare_bytes);
    closed();
    if(native)
    {
        CHECK(!removes);
        switch(mode)
        {
          case 1:lab_cancel++;break;
          case 2:stopping=1;break;
          case 3:wrong_card=1;break;
          case 4:studio_lab_auto=0;break;
          case 5:find(JPG)->exists=0;break;
          case 6:find(RAW)->exists=0;break;
          case 7:find(JPG)->mid[6]^=1;break;
          case 8:find(RAW)->tail[7]^=1;break;
          case 9:find(PND)->data[92]^=1;break;
          case 10:find(PND)->exists=0;break;
          case 11:image(JOK,100,7);break;
          case 12:image(BAK,8192,8);break;
          case 13:image(BRAW,8192,9);break;
          case 14:cancel_stat=1;break;
          case 15:no_mem=1;break;
          case 16:find(TMP)->size++;break;
          case 17:find(CTX)->size++;break;
          case 18:cut_open=1;break;
          case 19:cut_remove=1;break;
          case 20:cut_seek=1;break;
        }
        native=0;
    }
    return !lab_abort(token);
}
''' + probe + helpers + r'''
int main(void)
{
    for (unsigned v=0;v<8;v++)
    {
        native=(v&1);CURRENT_GUI_MODE=(v>>1)&1;
        studio_rt_spare_bytes=(v&4)?1063128:0;
        CHECK(!!lab_play_borrowed()==(v>=5));
    }
    CURRENT_GUI_MODE=0;
    studio_rt_spare_bytes=0;
    unsigned n=0;
    for (mode=0;mode<=20;mode++)
    {
        struct lab_request j=prepare();
        struct lab_request old=j;
        image(TMP,65536,65);image(CTX,4096,66);
        native=1;lab_paused=lab_wait=0;
        studio_lab_play_drops=studio_lab_play_resumes=studio_lab_play_refused=0;
        int rc=lab_after_play(&j,j.source_bytes,1063128,TMP,65536,4097);
        CHECK(!memcmp(&old,&j,sizeof(j)) && !lab_head && !lab_tail);
        CHECK(studio_lab_play_drops==1 && studio_lab_play_bytes==1063128);
        if (mode==0 || mode==16 || mode==17)
            CHECK(rc==LAB_REOPEN && studio_lab_play_resumes==1 && !studio_lab_play_refused);
        else if (mode>=5 && mode<=13)
            CHECK(rc==5 && lab_stage==51 && !studio_lab_play_resumes && studio_lab_play_refused==1);
        else if (mode==15)
            CHECK(rc==6 && lab_stage==62 && !studio_lab_play_resumes);
        else CHECK(rc==8 && !studio_lab_play_resumes);
        CHECK(lab_exists(TMP)==((mode>=1 && mode<=3)||mode==16));
        CHECK(lab_exists(CTX)==((mode>=1 && mode<=3)||mode==17||mode==19));
        CHECK(lab_exists(JPG)==(mode!=5) && lab_exists(RAW)==(mode!=6));
        CHECK(lab_exists(PND)==(mode!=10) && lab_exists(JOK)==(mode==11));
        CHECK(lab_exists(BAK)==(mode==12) && lab_exists(BRAW)==(mode==13));
        closed();
        n++;
    }
    printf("PASS %u re-entry cases and 8 gate combinations, no leaks or late writes\n",n);
    pressure();
    cancel_edges();
    power_edges();
    job_control();
    closed();
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='guard-',dir=out) as tmp:
    stage=Path(tmp)/'guard'
    opts=dict(TMPDIR=tmp)
    subprocess.run(['gcc','-x','c','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-function',
                    '-O2','-fno-strict-aliasing','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                    '-no-pie','-I',s28/'src/storage','-I',s28/'src/lab','-','-o',stage],
                   env={**os.environ,**opts},input=src.encode(),check=True)
    r=subprocess.run([stage],env={**os.environ,**opts},cwd=root,capture_output=True)
    print((r.stdout+r.stderr).decode(),end='')
    r.check_returncode()
    (out/'guard.log').write_bytes(r.stdout)
