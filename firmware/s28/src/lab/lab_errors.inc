/* SPDX-License-Identifier: GPL-2.0-or-later
 * Accessed by film_develop only. Publish a single stable error number
 * to the UI after releasing all buffers. No log writes on the GUI task. */
extern int studio_lab_max_region(void);
static volatile int lab_error,lab_wait;
static int lab_stage;
static void lab_handoff(void);
static struct lab_metrics {
    int heap,region,small,mode,tries,reopens;
    unsigned stall_ms[ST_REASON_COUNT],pause_reason,max_io_us;
    unsigned cr_src_us,cr_dest_us,cr_check_us,cr_pairs,cr_build_src_us,cr_shift_bytes,cr_align,split,jpg_done;
    unsigned jpg_work,cr_batch,pace_pause,pace_credit,pace_ms,settled;
    unsigned lut_parts,pressure_ms,fail_stage,fail_small,fail_max,before_small,during_small;
    unsigned thumb_us,finish_us,pair_order,second_ms,yield_max,probes;
    unsigned cr_phase[4],cr_chunk,cr_max_io_us;
    unsigned start,wait,dec,grade,enc,check,publish,paired,raw,raw_ms;
    unsigned kib,block,reused,rd,wr,read_us,write_us,outcome;
} lab_diag;
#define S28_CR_TRACE 1
static void lab_memory(void)
{
    lab_diag.heap=GetFreeMemForAllocateMemory();
    lab_diag.small=GetFreeMemForMalloc();
    lab_diag.region=studio_lab_max_region();
}
static int lab_failed(int stage,int result)
{
    lab_stage=stage;
    return result;
}
#include "rt_log.inc"

static void lab_record(const struct lab_request *j,int result)
{
    /* Append only to our own bounded log, never recreate an existing log
     * if opening or seeking it failed. No image content or camera ID. */
    ++rt_unsaved;
    if (lab_abort(j->token) || !rt_can_develop(1)) return;
    char path[32];
    uint32_t n=0;
    int exists=rt_log_next(path,&n,j->token);
    if (exists<0) return;
    char line[1664];
    snprintf(line,sizeof(line),"S28 %s film=%02d E%02d state=%d pct=%d free=%d max=%d small=%d pool=%d tries=%d reopen=%d paired=%d raw=%d rawms=%d queue=%d total=%d wait=%d dec=%d lut=%d enc=%d verify=%d publish=%d kb=%d block=%d reuse=%d rd=%d wr=%d tus=%d/%d wake=%d/%d pending=%d resume=%d ticket=%d job=0x%x recipe=0x%x outcome=%d review=%d",
             j->path,j->id,result==3?0:lab_error,result,studio_lab_progress,lab_diag.heap,
             lab_diag.region,lab_diag.small,lab_diag.mode,lab_diag.tries,lab_diag.reopens,
             lab_diag.paired,lab_diag.raw,lab_diag.raw_ms,lab_diag.start-j->enqueued,(unsigned)get_ms_clock()-lab_diag.start,
             lab_diag.wait,lab_diag.dec/1000,lab_diag.grade/1000,lab_diag.enc/1000,
             lab_diag.check,lab_diag.publish,lab_diag.kib,lab_diag.block,
             lab_diag.reused,lab_diag.rd,lab_diag.wr,lab_diag.read_us,lab_diag.write_us,
             lab_wakes[0],lab_wakes[1],j->slot,lab_diag.pair_order?0:j->restart>=3?j->restart:j->ready_bytes?2:j->restart,
             j->ticket_version,j->sequence,j->recipe,lab_diag.outcome,q_review);
    unsigned end=rt_describe(line,sizeof(line));
    if (lab_abort(j->token) || !rt_can_develop(1)) return;
    FILE *fp=exists?FIO_OpenFile(path,O_RDWR|O_SYNC):lab_create_new(path);
    if (!fp) return;
    int len=strlen(line), actual=0;
    if ((!n || FIO_SeekSkipFile(fp,0,SEEK_END)==n) &&
        !lab_abort(j->token) && rt_can_develop(1))
        actual=FIO_WriteFile(fp,line,len);
    FIO_CloseFile(fp);
    if (actual==len)
    {
        unsigned flags=cli();
        if ((int)(end-rt_saved)>0) rt_saved=end;
        sei(flags);
        --rt_unsaved;
    }
}
