/* SPDX-License-Identifier: GPL-2.0-or-later
 * Accessed by film_develop only. Publish a single stable error number
 * to the UI after releasing all buffers. No log writes on the GUI task. */
extern int studio_lab_max_region(void);
static volatile int lab_error,lab_wait;
static int lab_stage;
static struct {
    int heap,region,small,mode,tries,reopens;
} lab_diag;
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
static void lab_record(const struct lab_request *j,int result)
{
    /* Append only to our own bounded log, never recreate an existing log
     * if opening or seeking it failed. No image content or camera ID. */
    if (lab_abort(j->token) || lab_yield_needed() || menu_shown) return;
    const char *path="ML/FILM/S13.LOG";
    uint32_t n=0;
    int exists=!FIO_GetFileSize(path,&n);
    if (n>65000 || (!exists && lab_exists(path))) return;
    char line[192];
    snprintf(line,sizeof(line),"S13 %s film=%02d E%02d state=%d pct=%d free=%d max=%d small=%d pool=%d tries=%d reopen=%d\r\n",
             j->path,j->id,result==3?0:lab_error,result,studio_lab_progress,lab_diag.heap,
             lab_diag.region,lab_diag.small,lab_diag.mode,lab_diag.tries,lab_diag.reopens);
    FILE *fp=exists?FIO_OpenFile(path,O_RDWR|O_SYNC):FIO_CreateFile(path);
    if (!fp) return;
    if (!n || FIO_SeekSkipFile(fp,0,SEEK_END)==n) FIO_WriteFile(fp,line,strlen(line));
    FIO_CloseFile(fp);
}
