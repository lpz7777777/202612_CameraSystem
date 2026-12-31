/* SPDX-License-Identifier: GPL-2.0-or-later
 * Only film_develop may touch these files. Eight bounded log segments,
 * never recycle a full segment. No I/O in an input/property callback. */
#include "latency.inc"
static int rt_log_next(char *path,uint32_t *size,unsigned token)
{
    static unsigned cursor;
    while (cursor<8)
    {
        if (lab_abort(token) || !rt_can_develop(1)) return -1;
        snprintf(path,32,"ML/FILM/S28%s.LOG",
                 ((const char *[]){"","A","B","C","D","E","F","G"})[cursor]);
        *size=0;
        if (FIO_GetFileSize(path,size))
        {
            /* CreateFile can truncate. If a lookup failed on an existing
             * log, refuse creation on a successful independent open. */
            if (lab_exists(path) || lab_abort(token)) return -1;
            FILE *old=FIO_OpenFile(path,O_RDONLY|O_SYNC);
            if (old) { FIO_CloseFile(old); return -1; }
            return 0;
        }
        if (*size<=256*1024-1664) return 1;
        ++cursor;
    }
    return -1;
}

/* A bounded, explicitly truncated trace. Copy one record per short IRQ
 * mask so even a stalled formatter cannot delay a half-press. All time
 * fields are ms unless marked us. No pointers or image buffers. */
static unsigned rt_describe(char *line,unsigned cap)
{
    unsigned pos=strlen(line);
    unsigned flags=cli(),end=rt_next,count=end-rt_saved;
    unsigned missed=rt_lost;
    sei(flags);
    if (pos+896>=cap) return end;
    unsigned nd,nh;
    unsigned dial=st_p95(0,&nd),half=st_p95(1,&nh);
    unsigned keep=MIN(count,16u);
    snprintf(line+pos,cap-pos,
        " crpart=%d/%d/%d/%d chunk=%d maxus=%d/%d stalls=%d/%d/%d/%d/%d"
        " crio=%d/%d/%d/%d jpegus=%d/%d pair=%d/%d yieldus=%d/%d"
        " passio=%d/%d/%d/%d stream=%d/%d"
        " batch=%d pace=%d/%d/%d/%d alloc=%d/%d/%d/%d/%d/%d/%d"
        " latency=%d/%d/%d/%d ram=%d/%d/%d/%d/%d/%d lcd=%d/%d/%d/%d/%d skipped=%d unsaved=%d lost=%d trim=%d seq=%d trace=",
        lab_diag.cr_phase[0],lab_diag.cr_phase[1],lab_diag.cr_phase[2],lab_diag.cr_phase[3],
        lab_diag.cr_chunk,lab_diag.max_io_us,lab_diag.cr_max_io_us,
        lab_diag.stall_ms[ST_SHUTTER],lab_diag.stall_ms[ST_DEVICE],lab_diag.stall_ms[ST_VIEWFINDER],
        lab_diag.stall_ms[ST_PLAYBACK],lab_diag.stall_ms[ST_DIALOG],
        lab_diag.cr_src_us,lab_diag.cr_dest_us,lab_diag.cr_check_us,lab_diag.cr_pairs,
        lab_diag.thumb_us,lab_diag.finish_us,lab_diag.pair_order,lab_diag.second_ms,
        lab_diag.probes,lab_diag.yield_max,
        lab_diag.cr_align,lab_diag.cr_build_src_us,lab_diag.cr_src_us-lab_diag.cr_build_src_us,
        lab_diag.cr_shift_bytes,lab_diag.split,lab_diag.jpg_done,
        lab_diag.cr_batch,lab_diag.pace_pause,lab_diag.pace_credit,lab_diag.pace_ms,lab_diag.settled,
        lab_diag.lut_parts,lab_diag.pressure_ms,lab_diag.fail_stage,lab_diag.fail_small,
        lab_diag.fail_max,lab_diag.before_small,lab_diag.during_small,
        nd,dial,nh,half,studio_rt_live_bytes,studio_rt_peak,studio_rt_spare_bytes,studio_rt_photo_peak(),
        studio_rt_block_count(),studio_rt_denied,studio_rt_epoch,studio_rt_flips,studio_rt_drops,
        studio_paint_repairs,studio_paint_reuses,q_skipped,rt_unsaved-1,missed,count-keep,end);
    pos+=strlen(line+pos);
    for (unsigned i=0;i<keep && pos+44<cap;i++)
    {
        unsigned index=end-keep+i;
        flags=cli();
        int valid=rt_next-index<=ST_TRACE_COUNT;
        struct rt_sample v=rt_samples[index%ST_TRACE_COUNT];
        sei(flags);
        if (!valid) continue;
        snprintf(line+pos,cap-pos,"%x.%x.%x.%x,",v.stamp,v.kind,v.a,v.b);
        pos+=strlen(line+pos);
    }
    if (pos+2<cap) {line[pos++]='\r';line[pos++]='\n';line[pos]=0;}
    return end;
}
