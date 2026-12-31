/* S15. A foreground photo yields just a scanline. A longer transition
 * into Canon's menus or Live View needs to release photo-pool buffers.
 * Park only filter history. A non-pinned IJG stream has to be reopened. */
static int lab_play_ready(void)
{
    return lab_jpeg.handle && (!lab_running || lab_safe);
}
static int lab_yield_needed(void)
{
    return lab_viewing || lab_shooting || lens_info.job_state || get_halfshutter_pressed() ||
        lv || LV_PAUSED || sensor_cleaning || RECORDING || is_movie_mode() ||
        (gui_state!=GUISTATE_IDLE && !menu_shown && !PLAY_OR_QR_MODE) || is_intervalometer_running();
}
static int lab_release_needed(void)
{
    return !lab_shooting && !lens_info.job_state && !get_halfshutter_pressed() &&
           !lab_viewing && !QR_MODE && !RECORDING &&
           (lv || LV_PAUSED || is_movie_mode() ||
            (gui_state!=GUISTATE_IDLE && !menu_shown && !PLAY_MODE));
}
struct lab_filter {
    void *raw,*work,*bin;
    unsigned char *rgb;
    unsigned n,w,h,id;
    int pin;
};
static void lab_release(struct lab_filter *f)
{
    free(f->rgb);free(f->raw);free(f->bin);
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
    if (!lab_flush(io)) return 7;
    unsigned char *dma=io->push;
    int status=7;
    unsigned check=2166136261u,readback=2166136261u;
    unsigned lut=((const unsigned *)f->bin)[4];
    memcpy(context.bytes,f->work,head);
    FILE *fp=FIO_CreateFile(name);
    if (!fp) return 7;
    for (unsigned pos=head;pos<f->n;)
    {
        int count=MIN(io->capacity,f->n-pos);
        unsigned char *src=(unsigned char *)f->work+pos;
        if (lab_abort(token)) goto out;
        memcpy(dma,src,count);
        check=lab_sum(check,src,count);
        if (FIO_WriteFile(fp,dma,count)!=count) goto out;
        pos+=count;
    }
    FIO_CloseFile(fp);fp=0;
    if (io->borrowed&2)
    {
        free(io->dma);io->dma=io->push=0;
    }
    lab_release(f);
    if (!lab_sized(name,f->n-head)) goto out;
    lab_safe=1;
    if (!lab_pause(token,0)) goto out;
    lab_safe=0;
    if (!io->dma && !lab_pages(io)) {status=6;lab_stage=62;goto out;}
    dma=io->push;
    f->pin=0;
    f->bin=lab_load_lut(f->id);
    if (!f->bin || ((const unsigned *)f->bin)[4]!=lut) {status=4;goto out;}
    if (!lab_reserve(f)) {status=6;goto out;}
    if (!lab_jpeg.resume(f->work,f->n,f->bin,FILM_BIN_SIZE,f->id,f->w,f->h,context.bytes)) goto out;
    fp=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (!fp) goto out;
    for (unsigned pos=head;pos<f->n;)
    {
        int count=MIN(io->capacity,f->n-pos);
        unsigned char *dst=(unsigned char *)f->work+pos;
        if (lab_abort(token) || FIO_ReadFile(fp,dma,count)!=count) goto out;
        memcpy(dst,dma,count);
        readback=lab_sum(readback,dst,count);
        pos+=count;
    }
    if (check==readback) status=0;
out:
    if (fp) FIO_CloseFile(fp);
    if (!lab_stopping()) FIO_RemoveFile(name);
    return status;
}
static int lab_yield(struct lab_filter *f,struct lab_io *io,unsigned token,const char *tmp)
{
    lab_paused=1;lab_safe=1;
    while (lab_yield_needed() && !lab_abort(token))
    {
        if (lab_release_needed())
        {
            /* Never hold a shooting-pool JPEG stream across Canon mode
             * changes. Its absolute IJG pointers cannot be moved. */
            if (io->borrowed&1) return LAB_REOPEN;
            int rc=lab_park(f,io,token,tmp);
            if (rc) {lab_release(f);return rc;}
        }
        else msleep(40);
    }
    lab_paused=0;lab_safe=0;
    return lab_abort(token)?8:0;
}
