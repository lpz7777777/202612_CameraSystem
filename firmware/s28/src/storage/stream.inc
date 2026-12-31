/* Preserve the Canon directory order. MetaCtg sizes its first allocation
 * from IFD0 StripOffsets. A main preview at EOF can exhaust Canon's heap. */
static int cr_tick(struct cr_job *c,unsigned pos,int verify,FILE **source)
{
#ifdef S28_CR_TRACE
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
        if (*source) {FIO_CloseFile(*source);*source=0;cr_trim(c);}
        else if (c->pages>2 && (job_user_pause || !rt_can_develop(0))) cr_trim(c);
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
#ifdef S28_CR_TRACE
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

/* Reserve B for readback. Never pass an offset pointer to FIO. */
static int cr_emit(struct cr_job *c,FILE *out,unsigned n,int verify,
                   unsigned char *page,const unsigned char *tail,unsigned lead)
{
    if (!n) return !lead;
    if (!cr_running(c)) return 0;
    unsigned start=get_us_clock();
    int actual=verify?FIO_ReadFile(out,c->b,n):FIO_WriteFile(out,page,n);
    unsigned duration=(unsigned)get_us_clock()-start;
    if (duration>lab_diag.cr_max_io_us) lab_diag.cr_max_io_us=duration;
#ifdef S28_CR_TRACE
    if (verify) lab_diag.cr_check_us+=duration;
    else lab_diag.cr_dest_us+=duration;
#endif
    if (actual!=(int)n) return 0;
    if (!verify) return 1;
    if (lead && (lead>=n || !cr_equal(tail,c->b,lead))) return 0;
    return cr_equal(page,c->b+lead,n-lead);
}

static int cr_same(struct cr_job *c,const char *path,unsigned bytes,unsigned hash);
static inline unsigned char *cr_page(struct cr_job *c,unsigned i,int verify)
{
    return c->page[i+!!(verify && i)];
}

/* Three ranges in file order: original header/thumbnail, the JPEG scan,
 * then unchanged RGB and RAW strips. Never hold an original open across
 * native playback. Check the source before resuming at the next chunk. */
static int cr_copy(struct cr_job *c,int verify)
{
    if (!cr_running(c)) return CR_CHANGED;
    int align=verify || studio_lab_align;
#ifdef S28_CR_TRACE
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
            /* Batch only uniform interior pages. An existing DCIM
             * candidate on restart keeps single-page admission. */
            unsigned count=1,body=c->cap-CR_SECTOR;
            if (part && (n==c->cap || ahead) && (part==2 || off>=c->skip) &&
                !(written&511u) && c->shot->restart!=4)
            {
                unsigned available=c->pages-verify;
                count=MIN(available,(end-off)/n);
            }
            unsigned batch_at=count>2 ? get_ms_clock():0;
            unsigned char *saved=(verify?c->a:c->b)+body;
            unsigned char *tail=saved;
            unsigned last=end-off-count*n>=CR_SECTOR ? ahead:0;
            for (unsigned i=0;i<count;i++)
            {
                unsigned char *page=cr_page(c,i,verify);
                unsigned in=i?ahead:lead,outside=i+1==count?last:ahead;
                unsigned got=n-in+outside;
                if (n<=in || got>c->cap || !cr_read_page(src,page,got,verify)) goto done;
                if (!cr_running(c)) {result=CR_CHANGED;goto done;}
                if (c->shot->restart==4)
                {
                    if (!rt_can_develop(1)) {result=CR_CHANGED;goto done;}
                }
                else if (job_user_pause || !rt_can_develop(0)) goto interrupted;
                if (!verify && in)
                {
                    cr_slide(page,got,in);
                    memcpy(page,tail,in);
#ifdef S28_CR_TRACE
                    lab_diag.cr_shift_bytes+=got+in;
#endif
                }
                if (!verify) tail=page+body;
            }
            /* Readback leaves all source pages unshifted. Compare each
             * page with its original spans, including the previous tail. */
            if (verify) tail=saved;
            for (unsigned i=0;i<count;i++)
            {
                if (i)
                {
                    if (!cr_running(c)) {result=CR_CHANGED;goto done;}
                    if (job_user_pause || !rt_can_develop(0)) goto interrupted;
                }
                unsigned char *a=cr_page(c,i,verify);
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
                        if (lead) sum=lab_sum(sum,tail,lead);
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
                        if (!cr_emit(c,out,2,verify,a,0,0)) goto done;
                        a[0]=v0; a[1]=v1;
                        written+=2;
                    }
                }
                if (!cr_emit(c,out,emit,verify,a,tail,lead)) goto done;
                if (verify) tail=a+n-lead;
                lead=i+1==count?last:ahead;
                off+=n;written+=emit;
#ifdef S28_CR_TRACE
                if (!verify && (i&1)) ++lab_diag.cr_pairs;
#endif
            }
            /* Carry survives only inside the mandatory pair. Surplus
             * pages can be released before any wait or the next read. */
            if (lead && tail!=saved)
            {
                memcpy(saved,tail,lead);
#ifdef S28_CR_TRACE
                if (!verify) lab_diag.cr_shift_bytes+=lead;
#endif
            }
            /* One isolated slow transfer is common on this card. A
             * sustained 50 ms per read+write pair, or an exceptional
             * single transfer, retires read-ahead for the whole job. */
            if (c->pages>2 && (lab_diag.cr_max_io_us>=250000u ||
                (count>2 && (unsigned)get_ms_clock()-batch_at>=50u*count))) cr_trim(c);
            continue;
interrupted:
            FIO_CloseFile(src);src=0;
            cr_trim(c);
            /* Only the committed position survives. Reopen from off and
             * revalidate. No DCIM source remains open while waiting. */
        }
        FIO_CloseFile(src);src=0;
        if (part==1)
        {
            if (written!=c->start+c->length || (verify && sum!=c->jpg_hash)) goto done;
            memset(c->a,0,4);
            if (!cr_emit(c,out,c->new_rgb-written,verify,c->a,0,0)) goto done;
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
