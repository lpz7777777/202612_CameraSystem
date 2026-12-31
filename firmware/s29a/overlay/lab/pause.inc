/* SPDX-License-Identifier: GPL-2.0-or-later */
/* S15. A foreground photo yields just a scanline. A longer transition
 * into Canon's menus or Live View needs to release photo-pool buffers.
 * Park only filter history. A non-pinned IJG stream has to be reopened. */
static int lab_yield_needed(void)
{
    return job_user_pause || !rt_can_develop(0);
}
static int lab_release_needed(void)
{
    return !lab_shooting && !lens_info.job_state && !get_halfshutter_pressed() &&
           !QR_MODE && !RECORDING &&
           (lv || LV_PAUSED || is_movie_mode() ||
            (gui_state!=GUISTATE_IDLE && !menu_shown && !PLAY_MODE));
}
struct lab_filter {
    void *raw,*work,*bin;
    unsigned char *rgb;
    unsigned n,w,h,id;
    int pin;
    unsigned ctx_tmp; /* size+1 only if PLAY interrupted an existing LV park */
};
static void lab_release(struct lab_filter *f)
{
    free(f->rgb);free(f->raw);lab_lut_free(f->bin);
    f->rgb=f->raw=f->bin=f->work=0;
}
static int lab_reserve(struct lab_filter *f)
{
    f->raw=lab_alloc(f->n+8);
    f->rgb=lab_alloc(f->w*3);
    if (!f->raw || !f->rgb) return 0;
    f->work=(void*)(((uintptr_t)f->raw+7)&~(uintptr_t)7);
    memset(f->work,0,f->n);
    return 1;
}
/* PLAY has higher priority than making a new disk checkpoint. Drop
 * only an uncommitted attempt that really holds the photo pool. Close
 * all handles and free every work buffer before waiting here. No other
 * frame can overtake j, even when the ring is full. */
static int lab_after_play(struct lab_request *j,unsigned size,unsigned before,
                          const char *tmp,unsigned flushed,unsigned ctx)
{
    unsigned after=studio_rt_spare_bytes;
    studio_lab_play_bytes=before>after?before-after:0;
    ++studio_lab_play_drops;
    lab_paused=1;lab_wait=2;
    lab_status(1);
    studio_rt_trace(ST_EV_RETRY,ST_PLAYBACK,studio_lab_play_bytes);
    if (!lab_pause(j->token,1) || !q_allowed()) return 8;
    /* Private, closed, freshly created files only. Never attempt deletion
     * on shutdown, after cancellation, or if Canon retakes the card. */
    if (tmp && lab_sized(tmp,flushed) && !lab_abort(j->token) && rt_can_develop(1))
        FIO_RemoveFile(tmp);
    if (tmp && ctx && !lab_abort(j->token) && rt_can_develop(1))
    {
        char name[64];
        snprintf(name,sizeof(name),"%s",tmp);
        memcpy(name+strlen(name)-3,"CTX",4);
        if (lab_sized(name,ctx-1) && !lab_abort(j->token) && rt_can_develop(1))
            FIO_RemoveFile(name);
    }
    /* Recheck PND, any existing receipt, backup collisions, both source
     * fingerprints and recipe. A manual export cannot publish in place. */
    int valid;
    for (;;)
    {
        if (!lab_pause(j->token,1) || !q_allowed()) return 8;
        if (j->manual)
            valid=lab_sized(j->path,size) && (!j->identity || lab_same_photo(j))?1:-1;
        else
            valid=lab_retry_sources(j);
        if (!valid || lab_abort(j->token)) return 8;
        if (job_user_pause || !rt_can_develop(1)) continue;
        if (valid==2) return lab_failed(62,6); /* existing memory backoff */
        if (valid<0)
        {
            ++studio_lab_play_refused;
            return lab_failed(51,5);
        }
        ++studio_lab_play_resumes;
        return LAB_REOPEN;
    }
}
static int lab_park(struct lab_filter *f,struct lab_io *io,unsigned token,const char *tmp)
{
    union {uint64_t align; unsigned char bytes[512];} context;
    unsigned head=lab_jpeg.context();
    if (!head || head>sizeof(context) || head>=f->n) return 6;
    char name[64];
    snprintf(name,sizeof(name),"%s",tmp);
    int len=strlen(name);
    if (len<4) return 7;
    memcpy(name+len-3,"CTX",4);
    if (lab_exists(name) || lab_abort(token)) return 7;
    /* Flush the partial output block, then reuse the empty DMA page.
     * No extra heap allocation while Canon is requesting its own buffers. */
    if (lab_play_borrowed()) return LAB_PLAY_REOPEN;
    if (!lab_flush(io) || lab_abort(token)) return 7;
    unsigned char *dma=io->push;
    int status=7;
    unsigned check=2166136261u,readback=2166136261u;
    unsigned lut=lab_lut_sum(f->bin);
    memcpy(context.bytes,f->work,head);
    if (lab_play_borrowed()) return LAB_PLAY_REOPEN;
    FILE *fp=lab_create_new(name);
    if (!fp) return 7;
    for (unsigned pos=head;pos<f->n;)
    {
        int count=MIN(io->capacity,f->n-pos);
        unsigned char *src=(unsigned char *)f->work+pos;
        if (lab_abort(token)) goto out;
        if (lab_play_borrowed()) {status=LAB_PLAY_REOPEN;f->ctx_tmp=pos-head+1;goto out;}
        memcpy(dma,src,count);
        check=lab_sum(check,src,count);
        if (lab_abort(token) || FIO_WriteFile(fp,dma,count)!=count) goto out;
        pos+=count;
    }
    FIO_CloseFile(fp);fp=0;
    if (io->borrowed&2)
    {
        free(io->dma);io->dma=io->push=0;
    }
    lab_release(f);
    if (lab_abort(token) || !lab_sized(name,f->n-head)) goto out;
    if (!lab_pause(token,0)) goto out;
    if (!io->dma && !lab_pages(io)) {status=6;lab_stage=62;goto out;}
    dma=io->push;
    f->pin=0;
    int load_error=0;
    /* The input page can still hold unread camera JPEG bytes. Only the
     * already flushed output page is free to service LUT transfers. */
    f->bin=lab_get_lut(f->id,&load_error,&f->pin,dma);
    if (!f->bin) {status=load_error==63?6:4;goto out;}
    lab_diag.lut_parts=lab_lut_parts(f->bin);
    if (lab_lut_sum(f->bin)!=lut) {status=4;goto out;}
    if (!lab_reserve(f)) {status=6;goto out;}
    if (!lab_jpeg.resume(f->work,f->n,f->bin,lab_lut_len(f->bin),f->id,f->w,f->h,context.bytes)) goto out;
    if (lab_abort(token)) goto out;
    fp=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (!fp) goto out;
    for (unsigned pos=head;pos<f->n;)
    {
        int count=MIN(io->capacity,f->n-pos);
        unsigned char *dst=(unsigned char *)f->work+pos;
        if (lab_play_borrowed()) {status=LAB_PLAY_REOPEN;f->ctx_tmp=f->n-head+1;goto out;}
        if (lab_abort(token) || FIO_ReadFile(fp,dma,count)!=count) goto out;
        memcpy(dst,dma,count);
        readback=lab_sum(readback,dst,count);
        pos+=count;
    }
    if (check==readback) status=0;
out:
    if (fp) FIO_CloseFile(fp);
    if (status!=LAB_PLAY_REOPEN && q_allowed() && !PLAY_MODE && CURRENT_GUI_MODE!=GUIMODE_PLAY)
        FIO_RemoveFile(name);
    return status;
}
static int lab_yield(struct lab_filter *f,struct lab_io *io,unsigned token,const char *tmp)
{
    lab_paused=1;
    while (lab_yield_needed() && !lab_abort(token))
    {
        if (lab_play_borrowed()) return LAB_PLAY_REOPEN;
        if (lab_release_needed())
        {
            /* Never hold a shooting-pool JPEG stream across Canon mode
             * changes. Its absolute IJG pointers cannot be moved. */
            if (io->borrowed&1) return LAB_REOPEN;
            int rc=lab_park(f,io,token,tmp);
            if (rc) return rc; /* common owner cleanup in lab_develop */
        }
        else job_wait(0,token);
    }
    lab_paused=0;
    return lab_abort(token)?8:0;
}
