/* Preserve the Canon directory order. MetaCtg sizes its first allocation
 * from IFD0 StripOffsets. A main preview at EOF can exhaust Canon's heap. */
static int cr_tick(struct cr_job *c,unsigned pos,int verify,FILE **source)
{
    if (!cr_running(c)) return 0;
    /* An existing DCIM pair may only be checked, never reopened for write.
     * Leave playback/half-press immediately without waiting on an open file. */
    if (c->shot->restart==4)
    {
        if (!verify || !rt_can_develop(1)) return 0;
        lab_power_tick(get_ms_clock());
        cr_progress=51+pos/(c->total/50u+1);
        return 1;
    }
    /* Admission may change at any time. In particular, never call a
     * blocking wait after a successful probe with an open DCIM handle.
     * Finish at most the admitted chunk, then check again. */
    if (!*source || job_user_pause || !rt_can_develop(0))
    {
        if (*source) {FIO_CloseFile(*source);*source=0;}
        if (!lab_pause(c->shot->token,0) || !cr_running(c)) return 0;
    }
    lab_power_tick(get_ms_clock());
    cr_progress=1+50*verify+pos/(c->total/50u+1);
    return 1;
}

/* Both DMA pages are word-aligned. Avoid a byte-at-a-time uncached read
 * of the entire sensor strip. Compare every byte, including short tails. */
static __attribute__((optimize("O2,unroll-loops"))) int cr_equal(
    const unsigned char *a,const unsigned char *b,unsigned n)
{
    const uint32_t *x=(const uint32_t *)a,*y=(const uint32_t *)b;
    unsigned words=n/4, diff=0;
    while (words>=4)
    {
        unsigned x0=x[0],x1=x[1],x2=x[2],x3=x[3];
        diff|=(x0^y[0])|(x1^y[1])|(x2^y[2])|(x3^y[3]);
        x+=4;y+=4;words-=4;
    }
    return !diff && !memcmp(x,y,words*4+(n&3));
}
static int cr_emit(struct cr_job *c,FILE *out,unsigned n,int verify)
{
    if (!n) return 1;
    if (!cr_running(c)) return 0;
    unsigned start=get_us_clock();
    int actual=verify?FIO_ReadFile(out,c->b,n):FIO_WriteFile(out,c->a,n);
    unsigned duration=(unsigned)get_us_clock()-start;
    if (duration>lab_diag.cr_max_io_us) lab_diag.cr_max_io_us=duration;
    return actual==(int)n && (!verify || cr_equal(c->a,c->b,n));
}

static int cr_same(struct cr_job *c,const char *path,unsigned bytes,unsigned hash);

/* Three ranges in file order: original header/thumbnail, the JPEG scan,
 * then unchanged RGB and RAW strips. Never hold an original open across
 * native playback. Check the source before resuming at the next chunk. */
static int cr_copy(struct cr_job *c,int verify)
{
    if (!cr_running(c)) return CR_CHANGED;
    int result=verify?CR_VERIFY:CR_IO;
    FILE *src=0,*out=0;
    if (verify) out=FIO_OpenFile(c->tmp,O_RDONLY|O_SYNC);
    else if (lab_exists(c->tmp)) result=CR_COLLISION;
    else if (cr_running(c))
    {
        out=lab_create_new(c->tmp);
        if (out) c->created=1;
    }
    if (!out) goto done;
    unsigned char *a=c->a;
    unsigned written=0,sum=2166136261u;
    for (unsigned part=0;part<3;part++)
    {
        const char *name=part==1?c->shot->path:c->path;
        unsigned bytes=part==1?c->jpg_bytes:c->bytes;
        unsigned sig=part==1?c->jpg_head:c->raw_head;
        unsigned end=part==0?c->start:bytes;
        unsigned off=part==2?c->rgb:0;
        while (off<end)
        {
            if (!cr_tick(c,written,verify,&src)) { result=CR_CHANGED; goto done; }
            if (!src)
            {
                if (off && !cr_same(c,name,bytes,sig)) {result=CR_CHANGED;goto done;}
                src=FIO_OpenFile(name,O_RDONLY|O_SYNC);
                if (!src || (off && FIO_SeekSkipFile(src,off,SEEK_SET)!=off)) goto done;
            }
            /* End each large write on a sector boundary. This confines
             * the FAT read/modify/write penalty to the two splice points.
             * IFD0 and its tag fields always use full-sized blocks. */
            unsigned n=MIN(end-off,c->cap);
            if (part && n==c->cap)
            {
                unsigned dest=written;
                if (part==1 && written==c->start)
                {
                    unsigned skip=off<c->skip?c->skip-off:0;
                    if (skip+512<n) dest+=2u-skip;
                    else dest=0;
                }
                n-=dest&511u;
            }
            unsigned start=get_us_clock();
            if (FIO_ReadFile(src,a,n)!=(int)n) goto done;
            unsigned duration=(unsigned)get_us_clock()-start;
            if (duration>lab_diag.cr_max_io_us) lab_diag.cr_max_io_us=duration;
            if (!off && cr_hash(a)!=sig) {result=CR_CHANGED;goto done;}
            unsigned emit=n;
            if (!part)
            {
                if (off<=122 && 122<off+n) cr_put32(a+122-off,c->length);
                if (off<=71682 && 71682<off+n) cr_put32(a+(71682-off),c->new_rgb);
                if (off<=71818 && 71818<off+n) cr_put32(a+(71818-off),c->new_rgb+1746360u);
            }
            if (part==1)
            {
                if (verify) sum=lab_sum(sum,a,n);
                unsigned skip=off<c->skip?MIN(c->skip-off,n):0;
                emit=n-skip;
                if (skip && emit)
                    for (unsigned k=0;k<emit;k++) a[k]=a[skip+k];
                if (emit && written==c->start)
                {
                    unsigned char v0=a[0],v1=a[1];
                    a[0]=255;a[1]=216;
                    if (!cr_emit(c,out,2,verify)) goto done;
                    a[0]=v0; a[1]=v1;
                    written+=2;
                }
            }
            if (!cr_emit(c,out,emit,verify)) goto done;
            off+=n;written+=emit;
        }
        FIO_CloseFile(src);src=0;
        if (part==1)
        {
            if (written!=c->start+c->length || (verify && sum!=c->jpg_hash)) goto done;
            memset(a,0,4);
            if (!cr_emit(c,out,c->new_rgb-written,verify)) goto done;
            written=c->new_rgb;
        }
    }
    if (written==c->total) result=CR_NONE;
done:
    if (out) FIO_CloseFile(out);
    if (src) FIO_CloseFile(src);
    if (!result && !lab_sized(c->tmp,c->total)) result=CR_VERIFY;
    return result;
}
