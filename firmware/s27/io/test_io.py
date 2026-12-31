#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S25 / S27 (both modes) trace comparison and targeted development interruptions.
Uses host memory files built from local fixtures only. Run in WSL.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

here=Path(__file__).resolve().parent
root=here.parents[2]


def harness():
    src=(root/'firmware/s21/test_preview_faults.c').read_text()
    src=src[:src.index('static void check_equal(')]
    def change(old,new):
        nonlocal src
        if src.count(old)!=1:
            raise ValueError(f"unexpected fixture marker {old}")
        src=src.replace(old,new)
    change('static struct memfile load(',r'''
enum test_kind { BASE, SECOND_SHORT, SECOND_WRITE_SHORT, SECOND_BAD, SECOND_STOP,
                 SECOND_REOPEN, CARRY_BAD, CARRY_REOPEN, CARRY_TARGET,
                 SHIFT_BAD, SHIFT_SHORT, SHIFT_STOP, SHIFT_REOPEN, SHIFT_AFTER_PAIR,
                 SHIFT_ID, SHIFT_TAIL, SHIFT_BETWEEN_WRITES, LIMIT };
static int scenario,pause_next,resumed,corrupt_next;
static unsigned char *pool;
static struct {
    unsigned build_skew,skew_bytes,verify_count,read_bytes;
    unsigned switches,prev,reads,writes,write_bytes,verify_reads,verify_bytes,
             verify_input,unaligned,unaligned_write,largest;
} obs;
static struct { unsigned cr_chunk,cr_phase[4],wait,cr_max_io_us;
    unsigned cr_src_us,cr_dest_us,cr_check_us,cr_pairs;
    unsigned cr_build_src_us,cr_shift_bytes,cr_align; } lab_diag;
static void measure(int write, const unsigned char *p, unsigned n)
{
    CHECK((p==pool || p==pool+allocated) && n && n<=allocated);
    if (n>obs.largest) obs.largest=n;
    if (files[active].writing) {
        unsigned direction=write?2u:1u;
        if (obs.prev && obs.prev!=direction) ++obs.switches;
        obs.prev=direction;
        if (!write) ++obs.reads;
        else {
            ++obs.writes;obs.write_bytes+=n;
            if ((files[active].pos|n)&511u) ++obs.unaligned_write;
        }
    }
}
static struct memfile load(''')
    change('    memcpy(dst,f->data+f->pos,n);',r'''
    measure(0,dst,n);
    if (files[active].writing) {
        obs.read_bytes+=n;
        if ((f->pos|n)&511u) {++obs.build_skew;obs.skew_bytes+=n;}
    }
    if (files[active].opened && !files[active].writing) {
        if (f==files+active) {obs.verify_bytes+=n; ++obs.verify_reads;}
        else {++obs.verify_count;obs.verify_input+=n; if ((f->pos|n)&511u) ++obs.unaligned;}
    }
    memcpy(dst,f->data+f->pos,n);
    if (files[active].writing && f==files+JPEG && f->pos && n>allocated-512 &&
        n<allocated && !((f->pos+n)&511u) && !inject) {
        if (scenario==SHIFT_BAD) {++inject;dst[n-1]^=1;}
        if (scenario==SHIFT_SHORT) {++inject;--n;}
        if (scenario==SHIFT_STOP) {++inject;stopped=1;}
        if (scenario==SHIFT_REOPEN || scenario==SHIFT_ID)
            {++inject;dst[n-1]^=1;pause_next=1;}
    }
    if (scenario==SHIFT_ID && resumed && f==files+JPEG && !f->pos && n==4096) dst[1]^=1;
    if (scenario==SHIFT_TAIL && !inject && files[active].writing &&
        f==files+RAW && f->pos+n==f->len) {++inject;dst[n-1]^=1;}
    if (files[active].writing && dst==pool+allocated && !inject) {
        if (scenario==SECOND_SHORT) {++inject; --n;}
        if (scenario==SECOND_BAD) {++inject; dst[n-1]^=1;}
        if (scenario==SECOND_STOP) {++inject; stopped=1;}
        if (scenario==SECOND_REOPEN) {++inject; dst[n-1]^=1; pause_next=1;}
        if (scenario==SHIFT_AFTER_PAIR && n==allocated-512) {++inject;dst[n-1]^=1;}
        if (scenario==SHIFT_BETWEEN_WRITES && n==allocated-512) {++inject;dst[0]^=1;}
    }
    if (files[active].opened && !files[active].writing &&
        f==files+JPEG && f->pos && n>allocated-512 && n<allocated &&
        !((f->pos+n)&511u) && !inject) {
        if (scenario==CARRY_BAD) {++inject;dst[n-1]^=1;}
        if (scenario==CARRY_REOPEN) {++inject;dst[n-1]^=1; pause_next=1;}
        if (scenario==CARRY_TARGET) {++inject;corrupt_next=2;}
    }
    if (f==files+active && corrupt_next && !--corrupt_next) dst[0]^=1;''')
    change('    if (n==allocated) CHECK',r'''
    measure(1,src,n);
#if defined(ALIGN_BUILD)
    CHECK(!pause_next);
#endif
    if (scenario==SHIFT_BETWEEN_WRITES && inject && !resumed && src==pool)
        pause_next=1;
    if (scenario==SHIFT_AFTER_PAIR && inject && !resumed && src==pool+allocated)
        pause_next=1;
    if (scenario==SECOND_WRITE_SHORT && src==pool+allocated && !inject)
        {++inject; --n;}
    if (n==allocated) CHECK''')
    change('    if (commit) ++commit_now;',r'''
    CHECK(!files[RAW].opened && !files[JPEG].opened);
    if (pause_next==2) {pause_next=0;++resumed;}
    if (commit) ++commit_now;''')
    change('    if (commit || (fault!=RESUME',r'''
    if (pause_next) {pause_next=2;return 0;}
    if (commit || (fault!=RESUME''')
    change('    return malloc(n);','    return pool=malloc(n);')
    change('#include "cr2_preview.inc"',r'''
#ifdef OPT
#define S25_CR_TRACE 1
#define S27_CR_TRACE 1
#if defined(ALIGN_BUILD)
static int studio_lab_align=ALIGN_BUILD;
#endif
static void lab_handoff(void) {}
static unsigned lab_chunk_cap(void) {return limit;}
#endif
static int job_user_pause;
#define ST_EV_CARD 16
#define lab_create_new FIO_CreateFile
static int lab_vacant(const char *path) { return !lab_exists(path); }
static int q_source_ok(const struct lab_request *j,int raw) { CHECK(j && raw); return 1; }
static unsigned get_us_clock(void) {static unsigned now;return now+=10;}
static void studio_rt_trace(unsigned kind,unsigned result,unsigned cap)
{CHECK(kind==ST_EV_CARD && result<=12 && cap==lab_diag.cr_chunk);}
#include "cr2_preview.inc"''')
    change('    fault=mode;limit=cap;',r'''
    memset(&obs,0,sizeof(obs));memset(&lab_diag,0,sizeof(lab_diag));
    pause_next=resumed=corrupt_next=0;
    fault=mode;limit=cap;''')
    change('    if (mode==SUCCESS || expected==CR_SAVED) CHECK(allocated==cap && ticks);',
           '    if (expected==CR_SAVED) CHECK(allocated==cap && ticks);')
    return src+(here/'test_io_main.inc').read_text()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs',type=int,choices=range(1,11),default=1)
    parser.add_argument('--include-s23',action='store_true',help='also include S23 and S24')
    args=parser.parse_args()
    photos=[]
    for version in (['s23','s24','s25'] if args.include_s23 else ['s25']):
        base=root/f'private/organization/{version}-field/card'
        for raw in sorted((base/'ML/FILM/BACKUP/100CANON').glob('IMG_*.CR2')):
            out=base/'DCIM/100CANON'/raw.name
            photos.append((raw,out.with_suffix('.JPG'),out))
    if len(photos)!=(17 if args.include_s23 else 8): raise RuntimeError('missing fixtures')
    stats={}
    variants={'s25':None,'off':0,'on':1}
    with tempfile.TemporaryDirectory(prefix="s27-io-") as temp:
        c=Path(temp)/'trace.c'
        c.write_text(harness())
        for ver,align in variants.items():
            tree='s25' if align is None else 's27'
            binary=c.with_name(ver)
            cmd=['gcc','-std=c99','-Wall','-Wextra','-Werror','-O2','-fno-strict-aliasing',
                '-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie',
                '-I',root/f'firmware/{tree}/src/storage',c,'-o',binary,'-DOPT']
            if align is not None: cmd+=[f'-DALIGN_BUILD={align}']
            subprocess.run(cmd,check=True)
            for raw,jpg,out in photos:
                case=raw.stem
                for iteration in range(args.runs):
                    trials=case=='IMG_3150' and iteration==0
                    result=subprocess.run([binary,raw,jpg,out,str(int(trials))],
                                          stdout=subprocess.PIPE,text=True)
                    if result.returncode:
                        print(case,result.stdout,flush=True)
                        result.check_returncode()
                    results=[line.split()[1:] for line in result.stdout.splitlines()
                             if line.startswith('TRACE ')]
                    if len(results)!=4: raise AssertionError(case)
                    for columns in results:
                        cap,*row=map(int,columns)
                        key=(ver,case,cap)
                        if stats.setdefault(key,row)!=row: raise AssertionError(key)
                    print(f'PASS {ver} {case} run {iteration+1} all four caps'
                          +(f' and {16 if align else 8} targeted faults per cap' if trials else ''),flush=True)
    print('version cap_KiB files switches skew_reads skew_writes src_reads writes '
          'out_reads out_bytes verified_bytes input_bytes paired build_skew skew_bytes '
          'build_bytes shifted_bytes')
    for cap in (8192,16384,32768,65536):
        for ver in variants:
            rows=[row for (v,case,n),row in stats.items() if v==ver and n==cap]
            print(ver,cap//1024,len(rows),*(sum(col) for col in zip(*rows)))
        for raw,_,_ in photos:
            prev=stats['s25',raw.stem,cap]
            new=stats['on',raw.stem,cap]
            if not (prev==stats['off',raw.stem,cap] and prev[5:9]==new[5:9] and
                    prev[1:3]==new[1:3] and prev[12]==new[12] and new[9]>0 and
                    prev[10]>new[10] and prev[11]>new[11] and new[13]>0):
                raise AssertionError((raw.name,cap,prev,new))
    print("PASS all generated CR2 bytes identical, full verification retained")


if __name__=='__main__':
    main()
