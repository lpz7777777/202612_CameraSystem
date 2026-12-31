/* No access to W22 storage itself. A continuation requires a new, valid
 * output buffer after an accepted top-row read, never merely a flags match. */
static unsigned __attribute__((target("thumb"),noinline)) s36_base(struct d5_row *q)
{
    unsigned bytes=(q->wb&65535u)*(1+(q->wb>>16));
    if (!bytes || bytes>0x0f000000u || q->wn || q->wa ||
        q->wb!=shamem_read(0xc0f26610) || q->wflags!=shamem_read(0xc0f26604)) return 0;
    return s35_ram(shamem_read(0xc0f26608),bytes);
}
static int __attribute__((target("thumb"),noinline)) s36_continue(struct d5_row *q)
{
    unsigned addr=s36_base(q);
    if (q->wflags==0x20000001u) {
        if (trace36.change) return 0;
        if (!p35.mask[0]) st35.wfirst=addr;
        else if (st35.wfirst!=addr) st35.wfirst=0;
        return 1;
    }
    if (!p35.mask[0] || !st35.wfirst || !addr || addr==st35.wfirst ||
        (trace36.change && (st35.wnew!=addr || st35.segdim!=q->wb))) {
        ++trace36.reject;
        return 0;
    }
    if (!trace36.change) {
        st35.wnew=addr;
        st35.segdim=q->wb;
        trace36.change=d5.ticks;
    }
    ++trace36.accept;
    return 1;
}
static unsigned __attribute__((target("thumb"),noinline)) s36_changed(void)
{
    return shamem_read(0xc0f26604)!=0x20000003u ||
           shamem_read(0xc0f26610)!=st35.segdim ||
           (shamem_read(0xc0f26608)|0x40000000u)!=st35.wnew;
}
