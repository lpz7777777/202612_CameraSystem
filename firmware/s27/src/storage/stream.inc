/* Preserve the Canon directory order. MetaCtg sizes its first allocation
 * from IFD0 StripOffsets. A main preview at EOF can exhaust Canon's heap. */
static int cr_tick(struct cr_job *c,unsigned pos,int verify,FILE **source)
{
#ifdef S27_CR_TRACE
    lab_handoff();
#endif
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

/* Called with word-aligned pointers into DMA pages. Load contiguous
 * words in bursts, exit on the first mismatch and never read past n.
 * Keep the portable implementation for host fault-injection tests. */
#if defined(__arm__) && defined(CONFIG_700D_115)
static __attribute__((target("arm"),noinline,optimize("O2"))) int cr_equal(
    const unsigned char *a,const unsigned char *b,unsigned n)
{
    unsigned blocks=n>>4;
    if (blocks)
    {
        __asm__ volatile(
            "1: ldmia %0!, {r3-r6}\n"
            "   ldmia %1!, {r7-r10}\n"
            "   cmp r3,r7\n"
            "   cmpeq r4,r8\n"
            "   cmpeq r5,r9\n"
            "   cmpeq r6,r10\n"
            "   bne 2f\n"
            "   subs %2,%2,#1\n"
            "   bne 1b\n"
            "2:\n"
            : "+&r"(a), "+&r"(b), "+&r"(blocks)
            :
            : "r3","r4","r5","r6","r7","r8","r9","r10","cc","memory");
        if (blocks) return 0;
    }
    return !memcmp(a,b,n&15u);
}
#else
static int cr_equal(const unsigned char *a,const unsigned char *b,unsigned n)
{
    return !memcmp(a,b,n);
}
#endif

/* Pass the original page base to every FIO transfer. A read-ahead
 * fragment used for comparison lives inside the source DMA allocation. */
#define CR_SECTOR 512u
static int cr_read_page(FILE *src,unsigned char *page,unsigned n,int verify)
{
    unsigned start=get_us_clock();
    int actual=FIO_ReadFile(src,page,n);
    unsigned duration=(unsigned)get_us_clock()-start;
    if (duration>lab_diag.cr_max_io_us) lab_diag.cr_max_io_us=duration;
#ifdef S27_CR_TRACE
    lab_diag.cr_src_us+=duration;
    if (!verify) lab_diag.cr_build_src_us+=duration;
#else
    (void)verify;
#endif
    return actual==(int)n;
}

/* Right-shift a word-aligned page, moving its new tail into the last
 * sector in the same pass. Load each group completely before storing.
 * At most three trailing bytes precede the aligned ARM loop. */
#if defined(__arm__) && defined(CONFIG_700D_115)
static __attribute__((target("arm"),noinline,optimize("O2"))) void cr_slide(
    unsigned char *p,unsigned n,unsigned delta)
{
    while (n&3u) { --n; p[n+delta]=p[n]; }
    unsigned char *s=p+n,*d=s+delta;
    unsigned groups=n>>5;
    if (groups)
        __asm__ volatile(
            "1: ldmdb %0!, {r3-r10}\n"
            "   stmdb %1!, {r3-r10}\n"
            "   subs %2,%2,#1\n"
            "   bne 1b\n"
            : "+&r"(s), "+&r"(d), "+&r"(groups)
            :
            : "r3","r4","r5","r6","r7","r8","r9","r10","cc","memory");
    for (n&=31u; n; n-=4)
        __asm__ volatile(
            "ldr r3,[%0,#-4]!\n"
            "str r3,[%1,#-4]!\n"
            : "+&r"(s), "+&r"(d) : : "r3","memory");
}
#else
static void cr_slide(unsigned char *p,unsigned n,unsigned delta)
{
    while (n) { --n; p[n+delta]=p[n]; }
}
#endif

/* Input carry lives in the opposite page's reserved last sector.
 * Output carry starts at page + cap - 512, outside the bytes written.
 * Each DMA still uses its original page base. No third allocation. */
static int cr_build_page(struct cr_job *c,FILE *src,unsigned char *page,
                         unsigned n,unsigned lead,unsigned ahead)
{
    unsigned body=c->cap-CR_SECTOR;
    if (n<=lead || n>c->cap || ((lead|ahead)&3u) ||
        lead>=CR_SECTOR || ahead>=CR_SECTOR ||
        (ahead && (n!=body || (lead && lead!=ahead)))) return 0;
    unsigned bytes=n-lead+ahead;
    if (!cr_read_page(src,page,bytes,0)) return 0;
    if (lead)
    {
        unsigned char *prev=page==c->a?c->b:c->a;
        cr_slide(page,bytes,lead);
        memcpy(page,prev+body,lead);
#ifdef S27_CR_TRACE
        lab_diag.cr_shift_bytes+=bytes+lead;
#endif
    }
    return 1;
}
static int cr_emit(struct cr_job *c,FILE *out,unsigned n,int verify,unsigned lead)
{
    if (!n) return !lead;
    if (!cr_running(c)) return 0;
    unsigned start=get_us_clock();
    int actual=verify?FIO_ReadFile(out,c->b,n):FIO_WriteFile(out,c->a,n);
    unsigned duration=(unsigned)get_us_clock()-start;
    if (duration>lab_diag.cr_max_io_us) lab_diag.cr_max_io_us=duration;
#ifdef S27_CR_TRACE
    if (verify) lab_diag.cr_check_us+=duration;
    else lab_diag.cr_dest_us+=duration;
#endif
    if (actual!=(int)n) return 0;
    if (!verify) return 1;
    if (lead && (lead>=n || !cr_equal(c->a+c->cap-CR_SECTOR,c->b,lead))) return 0;
    return cr_equal(c->a,c->b+lead,n-lead);
}

static int cr_same(struct cr_job *c,const char *path,unsigned bytes,unsigned hash);

/* Three ranges in file order: original header/thumbnail, the JPEG scan,
 * then unchanged RGB and RAW strips. Never hold an original open across
 * native playback. Check the source before resuming at the next chunk. */
static int cr_copy(struct cr_job *c,int verify)
{
    if (!cr_running(c)) return CR_CHANGED;
    int align=verify || studio_lab_align;
#ifdef S27_CR_TRACE
    if (!verify) lab_diag.cr_align=!!align;
#endif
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
        unsigned off=part==2?c->rgb:0,lead=0;
        while (off<end)
        {
            if (!cr_tick(c,written,verify,&src)) { result=CR_CHANGED; goto done; }
            if (!src)
            {
                lead=0; /* Revalidate the file and reread unconsumed data. */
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
            /* In both passes each candidate sector may be backed by
             * two original spans until the end of the displaced strip:
             * the previous page's tail (lead), then n-lead fresh bytes.
             * Save at most 508 bytes, so all following source reads also
             * start and end on sectors. No skew handling in the metadata
             * or in a short/non-word-aligned splice. */
            unsigned ahead=0;
            if (align && part && (part==2 || off>=c->skip) &&
                !(written&511u) && !(off&3u) && (off&511u) && end-off>=c->cap)
            {
                n=c->cap-CR_SECTOR;
                ahead=CR_SECTOR-(off&511u);
            }
            if (lead && n>c->cap-CR_SECTOR) n=c->cap-CR_SECTOR;
            if (verify)
            {
                if (n<=lead || !cr_read_page(src,a,n-lead+ahead,1)) goto done;
            }
            else
            {
                if (!cr_build_page(c,src,a,n,lead,ahead)) goto done;
                if (!cr_running(c)) {result=CR_CHANGED;goto done;}
                if (job_user_pause || !rt_can_develop(0))
                {
                    /* No bytes committed yet. Reopen at off and discard
                     * the whole prefetch, including the incoming carry. */
                    FIO_CloseFile(src);src=0;
                    continue;
                }
            }
            /* Pair complete, aligned output pages. The second page can
             * keep a new carry only if a full sector remains afterwards. */
            int paired=!verify && part && (n==c->cap || ahead) && end-off>=2*n &&
                (part==2 || off>=c->skip) && !(written&511u);
            unsigned next=paired && end-off-2*n>=CR_SECTOR?ahead:0;
            if (paired)
            {
                if (!cr_build_page(c,src,c->b,n,ahead,next)) goto done;
                if (!cr_running(c)) {result=CR_CHANGED;goto done;}
                if (job_user_pause || !rt_can_develop(0))
                {
                    FIO_CloseFile(src);src=0;
                    continue;
                }
            }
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
                if (verify)
                {
                    if (lead) sum=lab_sum(sum,a+c->cap-CR_SECTOR,lead);
                    sum=lab_sum(sum,a,n-lead);
                }
                unsigned skip=off<c->skip?MIN(c->skip-off,n):0;
                emit=n-skip;
                if (skip && emit)
                    for (unsigned k=0;k<emit;k++) a[k]=a[skip+k];
                if (emit && written==c->start)
                {
                    unsigned char v0=a[0],v1=a[1];
                    a[0]=255;a[1]=216;
                    if (!cr_emit(c,out,2,verify,0)) goto done;
                    a[0]=v0; a[1]=v1;
                    written+=2;
                }
            }
            if (!cr_emit(c,out,emit,verify,lead)) goto done;
            /* On the first skewed read the tail is already in its slot.
             * Thereafter it ends exactly where that slot starts. */
            if (verify && ahead && lead) memcpy(a+c->cap-CR_SECTOR,a+n-lead,ahead);
            if (!verify && ahead && !paired)
            {
                memcpy(c->b+c->cap-CR_SECTOR,a+c->cap-CR_SECTOR,ahead);
#ifdef S27_CR_TRACE
                lab_diag.cr_shift_bytes+=ahead;
#endif
            }
            lead=ahead;
            off+=n;written+=emit;
            if (paired)
            {
                if (!cr_running(c)) {result=CR_CHANGED;goto done;}
                if (job_user_pause || !rt_can_develop(0))
                {
                    /* Roll the logical source cursor back by one page. */
                    FIO_CloseFile(src);src=0;
                    continue;
                }
                /* cr_emit writes the first page. Borrow the second one
                 * for just this call and always restore the allocation. */
                c->a=c->b;
                int ok=cr_emit(c,out,n,0,0);
                c->a=a;
                if (!ok) goto done;
#ifdef S27_CR_TRACE
                ++lab_diag.cr_pairs;
#endif
                lead=next;
                off+=n;written+=n;
            }
        }
        FIO_CloseFile(src);src=0;
        if (part==1)
        {
            if (written!=c->start+c->length || (verify && sum!=c->jpg_hash)) goto done;
            memset(a,0,4);
            if (!cr_emit(c,out,c->new_rgb-written,verify,0)) goto done;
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
