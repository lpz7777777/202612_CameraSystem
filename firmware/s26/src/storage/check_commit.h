/* SPDX-License-Identifier: GPL-2.0-or-later
 * Included after cr2_preview.inc. Reboot after the last rename, before
 * ticket cleanup. Verify both complete files without writing to DCIM.
 * A missing destination might have been deleted by the photographer. */
#ifndef STUDIO_S23_CHECK_COMMIT_H
#define STUDIO_S23_CHECK_COMMIT_H
static int q_checked_jpg(struct lab_request *j)
{
    if (lab_abort(j->token) || !rt_can_develop(1) || !lab_sized(j->path,j->ready_bytes))
        return 0;
    unsigned cap=65536;
    unsigned char *buf=0;
    for (;cap>=4096;cap/=2)
    {
        buf=studio_rt_alloc(ST_RT_LAB,cap,MEM_DMA|MEM_LAB_PIN);
        if (buf) break;
    }
    if (!buf) return 0;
    FILE *f=!lab_abort(j->token)?FIO_OpenFile(j->path,O_RDONLY|O_SYNC):0;
    unsigned remain=j->ready_bytes,sum=2166136261u;
    while (f && remain && !lab_abort(j->token) && rt_can_develop(1))
    {
        unsigned n=MIN(cap,remain);
        if (FIO_ReadFile(f,buf,n)!=(int)n) break;
        sum=lab_sum(sum,buf,n);
        remain-=n;
        lab_power_tick(get_ms_clock());
    }
    if (f) FIO_CloseFile(f);
    free(buf);
    return !remain && sum==j->ready_sum && !lab_abort(j->token) &&
           lab_sized(j->path,j->ready_bytes);
}
static int q_checked_raw(struct lab_request *j)
{
    char old[48];
    snprintf(old,sizeof(old),"ML/FILM/BACKUP/%s",j->path+8);
    memcpy(old+32,".CR2",5);
    struct cr_job c={.shot=j,.path=old,.jpg_bytes=j->ready_bytes,
                     .jpg_hash=j->ready_sum,.bytes=j->raw_bytes};
    memcpy(c.tmp,j->path,25);
    memcpy(c.tmp+25,".CR2",5);
    if (j->restart!=4 || j->cr_mode!=1 || !cr_running(&c) ||
        !rt_can_develop(1) || !lab_sized(c.path,c.bytes) ||
        c.bytes<2u*1024*1024 || c.bytes>64u*1024*1024 || c.jpg_bytes<8192)
        return CR_CHANGED;
    for (c.cap=65536;c.cap>=8192;c.cap/=2)
    {
        c.a=studio_rt_alloc(ST_RT_LAB,2*c.cap,MEM_DMA|MEM_LAB_PIN);
        if (c.a) break;
    }
    if (!c.a) return CR_MEMORY;
    c.b=c.a+c.cap;
    lab_diag.cr_chunk=c.cap;
    unsigned start=get_ms_clock();
    int result=CR_CHANGED;
    if (cr_running(&c) && rt_can_develop(1) && q_same(j,old,1,c.a))
        result=cr_prepare(&c);
    lab_diag.cr_phase[0]=(unsigned)get_ms_clock()-start;
    if (!result)
    {
        start=get_ms_clock();
        /* Verify mode opens c.tmp read-only. Its size, header, every
         * embedded JPEG byte and both original strips must match. */
        if (cr_running(&c) && rt_can_develop(1) && lab_sized(c.tmp,c.total))
            result=cr_copy(&c,1);
        else result=CR_CHANGED;
        lab_diag.cr_phase[2]=(unsigned)get_ms_clock()-start;
    }
    free(c.a);
    return result?result:CR_SAVED;
}
static int q_finish_checked(struct lab_request *j)
{
    if (!lab_pause(j->token,1) || !studio_lab_auto || cr_recovery) return 8;
    studio_lab_state=2;
    studio_lab_progress=99;
    lab_stage=73;
    unsigned start=get_ms_clock();
    int ok=0;
    if (j->restart==3 && j->cr_mode!=1)
    {
        ok=q_checked_jpg(j);
        lab_diag.check=(unsigned)get_ms_clock()-start;
        char raw[32];memcpy(raw,j->path,25);memcpy(raw+25,".CR2",5);
        if (ok && !lab_abort(j->token)) lab_diag.paired=!!lab_exists(raw);
    }
    else if (j->restart==4 && j->cr_mode==1)
    {
        lab_diag.paired=1;
        cr_progress=51;
        lab_diag.raw=q_checked_raw(j);
        lab_diag.raw_ms=(unsigned)get_ms_clock()-start;
        cr_progress=0;
        ok=lab_diag.raw==CR_SAVED;
    }
    if (lab_abort(j->token)) return 8;
    if (!ok) {q_mark_review(j->slot);return 7;}
    snprintf(lab_output,sizeof(lab_output),"%s",j->path+17);
    studio_lab_progress=100;
    return 3;
}
#endif
