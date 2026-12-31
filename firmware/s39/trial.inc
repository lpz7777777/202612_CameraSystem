/* SPDX-License-Identifier: GPL-2.0-or-later
 * Test+ only. Without the original pinned 3245 prefix no codec is started.
 * Retain all camera-facing pages and the job records until cold restart. */
#define J38_INFO 0x81200540u
#define J38_YUV (J38_INFO+1u)
#define J38_JPG (J38_INFO+25u)
#if defined(SL_HOST_TEST)
#define j38_used 0
#define j38_read(a,b,c,d) 0
#define j38_start() 3
#else
#include "exmem.h"
#include "s39_band.h"
#define T39 __attribute__((noinline,target("thumb")))
static volatile unsigned j38_used;
static unsigned j38_epoch;
static struct session39 *j39;
static unsigned time39(void){return (unsigned)get_us_clock();}
static unsigned small39(void){return GetFreeMemForMalloc();}
static unsigned heap39(void){return GetFreeMemForAllocateMemory();}
static unsigned *new39(void *a,unsigned n){return (unsigned*)CreateMemorySuite(a,n,0);}
static void delay39(unsigned t){msleep(t);}
static void *alloc39(unsigned n,int dma)
{
    return dma ? __mem_malloc(n,MEM_DMA|MEM_LAB,__FILE__,__LINE__) : lab_alloc(n);
}
static void dispose39(void *p){free(p);}
static void *lut39(unsigned id,unsigned *n)
{
    void *b=lab_get_lut(id,0,0,0);
    *n=lab_lut_len(b);
    return b;
}
static int T39 safe39(void)
{
    return h34_enabled() && sl_grant(j38_epoch,2) && j39 && j39->r.seq==rs_seq &&
        rs_available() && !sl_busy() && !lab_error && !ml_shutdown_requested &&
        !gui_menu_shown() && !CURRENT_GUI_MODE && !gui_state &&
        !sl_panel_on() && (icu_uilock & 0xffff)==95 && battery_level_bars>=2 &&
        GetFreeMemForMalloc()>=20480 && !job_user_pause && !lab_stopping();
}
static int T39 read39(unsigned char *p)
{
    const char *path="ML/FILM/BACKUP/100CANON/IMG_3245.JPG";
    static const unsigned char hash[32]={0x06,0xae,0xed,0x75,0xf2,0x1f,0x21,0x7a,0x03,0x55,0xde,0x22,0xef,0x23,0x75,0xe9,0xc5,0xef,0x71,0xf2,0x14,0x3f,0x63,0x08,0x9c,0x1c,0x63,0xbf,0xe2,0x7d,0xee,0xc1};
    if(!lab_sized(path,6186093)) return 0;
    FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    if(!f) return 0;
    unsigned k=0;
    while(k<138350 && safe39()){
        int n=MIN(138350u-k,32768u);
        if(FIO_ReadFile(f,p+k,n)!=n) break;
        k+=n;
    }
    FIO_CloseFile(f);
    if(k!=138350) return 0;
    /* Strip EXIF. First seven MCU rows end in two one-bit pad positions.
     * The digest binds the entropy, dimensions, tables and padding. */
    for(k=2;k<JPG39-2;k++) p[k]=p[k+25976];
    p[0]=255;p[1]=216;p[141]=0;p[142]=56;
    p[k]=255;p[k+1]=217;
    memset(p+JPG39,0,IN39-JPG39);
    CSha256 sha;Sha256_Init(&sha);Sha256_Update(&sha,p,JPG39);
    return sl_equal(&sha,hash);
}
static void j38_task(void *unused)
{
    (void)unused;
    struct session39 *s=j39;
    s->api=(struct ops39){alloc39,delay39,time39,safe39,new39,read39,lut39,
                          lab_lut_free,dispose39,small39,heap39};
    if(safe39() && lab_codec() && lab_jpeg.band39 && safe39()) lab_jpeg.band39(s);
    else s->r.fail=50;
    D5_FENCE();
    s->r.done=1;
}
static int __attribute__((noinline)) j38_start(void)
{
    if(j38_used || !h34_enabled() || d5_active || GetFreeMemForMalloc()<20480) return 3;
    j39=lab_alloc(sizeof(*j39));
    if(!j39) return 3;
    memset(j39,0,sizeof(*j39));
    j38_epoch=rs_epoch;
    j39->r.magic=0x39334a49;
    j39->r.seq=rs_seq;
    j38_used=1;
    if(!d5_begin(rs_seq)) {j39->r.fail=40;j39->r.done=1;return 4;}
    unsigned task=task_create("StudioBand",0x1c,0x5000,j38_task,0);
    if(!task || (task&1)) {j39->r.fail=41;j39->r.done=1;return 4;}
    return 2;
}
static int __attribute__((noinline)) j38_read(void *buf,unsigned off,unsigned n,unsigned id)
{
    if(!j38_used || !j39 || !h34_enabled() || j38_epoch!=sl_epoch || j39->r.seq!=rs_seq) return 0;
    struct report39 *r=&j39->r;
    if(id==J38_INFO && !off && n==sizeof(*r)){
        unsigned key=cli();
        memcpy(buf,r,n);
        sei(key);
        return 1;
    }
    if(!r->done || d5_active || r->fail || r->guard || r->phase!=6 || r->encoded!=C39) return 0;
    D5_FENCE();
    unsigned char *p;
    unsigned limit;
    if(id==J38_YUV){p=j39->slab[0].dst;limit=Y39;}
    else if(id>J38_YUV && id<=J38_YUV+C39){p=j39->slab[id-J38_YUV].src;limit=P39;}
    else if(id>J38_YUV+C39 && id<=J38_JPG){
        unsigned i=id-J38_YUV-C39;
        p=j39->slab[i].dst;limit=r->length[i-1];
        if(limit>=CAP39) return 0;
    }else return 0;
    if(!p || off>=limit || !n || n>limit-off) return 0;
    memcpy(buf,p+off,n);
    return 1;
}
#endif
