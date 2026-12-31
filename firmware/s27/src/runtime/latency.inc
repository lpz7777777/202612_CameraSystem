/* GPL-2.0-or-later. Per-boot software times. Single writer per lane.
 * Compact cumulative histogram with conservative P95 upper bounds.
 * IRQ mask only for 32-byte snapshot or counter update, never sorting/I/O. */
static const unsigned short st_bounds[]={1,5,10,16,25,33,50,66,80,100,150,250,500,1000,1001};
struct st_latency { unsigned short n,b[15]; };
static struct st_latency st_timings[2];

void studio_latency_record(unsigned lane,unsigned elapsed_us)
{
    if (lane>1) return;
    unsigned i=0;
    while (i<14 && elapsed_us>1000u*st_bounds[i]) ++i;
    struct st_latency *p=st_timings+lane;
    unsigned f=cli();
    if (p->n<65535) {++p->n; ++p->b[i];}
    sei(f);
}

static unsigned st_p95(unsigned lane, unsigned *samples)
{
    unsigned f=cli();
    struct st_latency d=st_timings[lane];
    sei(f);
    *samples=d.n;
    if (!d.n) return 0;
    unsigned rank=d.n-d.n/20;
    for (int i=0;i<15;i++)
    {
        if (d.b[i]>=rank) return st_bounds[i];
        rank-=d.b[i];
    }
    return 1001;
}
