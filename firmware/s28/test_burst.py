#!/usr/bin/env python3
"""Exercise the release ring operations, including full and wrapped rings."""
import subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parent
src=(root/"src/lab/lab.inc").read_text()
struct=src[src.index("struct lab_request {"):src.index("static void studio_queue_init")]
test="""
#include <assert.h>
#include <string.h>
#include <stdint.h>
#include <stdio.h>
""" + struct + """
static unsigned lab_head, lab_tail, lab_cancel, now, disabled;
static unsigned job_user_pause, studio_lab_auto=1,studio_lab_raw=1,cr_recovery,studio_lab_burst=1;
static struct {unsigned action;}job_request;
static struct lab_metrics {unsigned second_ms,pair_order,wait,tag;}lab_diag;
static unsigned get_ms_clock(void){assert(!disabled);return now;}
static int rt_can_develop(int commit){assert(!disabled);return commit;}
static int lab_abort(unsigned token){return token!=lab_cancel;}
static unsigned cli(void){assert(!disabled);disabled=1;return 0;}
static void sei(unsigned f){assert(disabled&&!f);disabled=0;}
#include "burst.inc"

static struct lab_request make(unsigned slot) {
    return (struct lab_request){.id=(int)slot%10+1,.slot=slot,.seal=slot*7,
       .sequence=5000+slot,.cr_mode=1,.ticket_version=2,.token=lab_cancel};
}
static struct lab_request take(void) {
    assert(lab_tail!=lab_head);return lab_queue[lab_head++%LAB_QSIZE];
}
static struct lab_request queue[LAB_QSIZE];
static void exercise(unsigned h, unsigned n) {
    memset(lab_turns,0,sizeof(lab_turns));
    lab_head=h;lab_tail=h+n;lab_queue=queue;
    struct lab_request a=make(1);
    for(unsigned i=0;i<n;i++)queue[(h+i)%LAB_QSIZE]=make(i+2);
    now=0xffffff00u;
    lab_diag=(struct lab_metrics){.tag=17,.wait=5};
    assert(lab_split(&a,2049,75)==(n>0&&n<32));
    if (!n||n==32){assert(lab_head==h && lab_tail==h+n);return;}
    assert(lab_tail-lab_head==n+1);
    struct lab_request b=take();assert(b.slot==2 && !b.ready_bytes);
    now+=1500;lab_diag.tag=29;
    assert(lab_split(&b,2051,76));
    now+=100;
    struct lab_request first=take();
    assert(first.slot==1 && first.ready_bytes==2049 && first.ready_sum==75);
    struct lab_request changed=first;changed.seal++;
    assert(!lab_join(&changed,now));
    assert(lab_join(&first,now) && lab_diag.tag==17 && lab_diag.pair_order==1 &&
           lab_diag.second_ms==1600 && lab_diag.wait==1605 && !lab_join(&first,now));
    assert(!lab_split(&first,2049,75));
    now+=200;
    struct lab_request second=take();
    assert(second.slot==2 && second.ready_bytes==2051 && second.ready_sum==76);
    assert(lab_join(&second,now) && lab_diag.tag==29 && lab_diag.pair_order==2 &&
           lab_diag.second_ms==300 && lab_diag.wait==305);
    for(unsigned i=1;i<n;i++)assert(take().slot==i+2);
    assert(lab_head==lab_tail && !disabled);
}
#define REFUSE(k,v) do {unsigned old=(k);(k)=(v);assert(!lab_split(&a,1024,1));(k)=old; \
                         assert(!disabled && lab_head==0 && lab_tail==1);} while(0)
int main(void) {
    for(unsigned i=0;i<64;i++)for(unsigned n=0;n<=32;n++)exercise(i-32u,n);
    struct lab_request a=make(1);lab_head=0;lab_tail=1;queue[0]=make(2);
    REFUSE(studio_lab_burst,0);REFUSE(cr_recovery,1);REFUSE(studio_lab_raw,0);
    REFUSE(studio_lab_auto,0);REFUSE(lab_cancel,99);REFUSE(job_user_pause,1);
    REFUSE(job_request.action,1);REFUSE(a.manual,1);REFUSE(a.slot,0);
    REFUSE(a.restart,1);REFUSE(a.ready_bytes,100);REFUSE(a.ticket_version,1);
    REFUSE(a.cr_mode,2);REFUSE(queue[0].token,12);REFUSE(queue[0].slot,1);
    REFUSE(queue[0].manual,1);REFUSE(queue[0].restart,1);
    REFUSE(queue[0].ready_bytes,6000);REFUSE(queue[0].cr_mode,0);
    assert(lab_split(&a,1024,1));++lab_cancel;
    struct lab_request cancelled=queue[0];cancelled.token=lab_cancel;
    assert(!lab_join(&cancelled,now));assert(!lab_split(&a,1024,1));
    puts("PASS 2112 ring layouts, 19 exclusions, expiry, checksum, timer wrap, no duplicate work");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe=Path(tmp)/"burst"
    subprocess.run(["gcc","-O2","-std=gnu11","-Wall","-Wextra","-Werror","-fsanitize=address,undefined",
        "-fno-sanitize-recover=all","-no-pie","-I",str(root/"src/lab"),"-x","c","-","-o",str(exe)],
        input=test.encode(),check=True)
    subprocess.run([str(exe)],check=True)
