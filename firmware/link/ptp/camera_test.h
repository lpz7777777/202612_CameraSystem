/* SPDX-License-Identifier: GPL-2.0-or-later
 * Private simulator fixture. NOT included in shipping firmware.
 * No permission shortcuts. Only the simulated UI may grant Read/Upload and
 * invoke the updater. The camera callbacks and updater are unmodified. */
#ifndef SL_EMULATED_TRANSPORT
#error Only for the isolated camera test
#endif
#define SLPKG "B:/ML/TARGET.PKG"
static volatile unsigned t_step,t_error,t_size,t_reply,t_pos,t_chunks,t_packets;
static unsigned t_name,t_len,t_mode;
static char t_json[SL_JSON];
static unsigned char t_sha[32];
static CSha256 t_hash;
static FILE *t_source;
static int t_tx(struct ptp_handle *h,void *p,int n,int total,int a,int b,int c)
{
    if (n<1 || n!=total || (unsigned)n>SL_PACKET) return 1;
    if (t_mode==3)
    {
        if ((unsigned)n!=t_len) return 2;
        Sha256_Update(&t_hash,p,n);
        return 0;
    }
    if ((unsigned)n>=sizeof(t_json)) return 3;
    memcpy(t_json,p,n);
    t_json[n]=0;
    return 0;
}
static int t_rx(struct ptp_handle *h,void *p,size_t n,void (*cb)(void*,int),void *arg)
{
    return !(t_source && !cb && !arg && n==t_len && FIO_ReadFile(t_source,p,n)==(int)n);
}
static int t_begin(struct ptp_handle *h) {return t_len;}
static int t_finish(struct ptp_handle *h,struct ptp_msg *m)
{
    t_reply=m->session==15 && m->transaction==t_packets ? m->id:0;
    return 0;
}
static int t_call(unsigned cmd,unsigned id,unsigned off,unsigned len,unsigned expect)
{
    struct ptp_context ctx={
        .send_data=t_tx,.recv_data=t_rx,.get_data_size=t_begin,.send_resp=t_finish
    };
    t_name=id;t_len=len;t_mode=cmd;t_reply=0;t_packets++;
    ptp_handler_0x9997(NULL,&ctx,0x9997,15,t_packets,cmd,id,off,len,cmd==1?0:sl_epoch);
    return t_reply==expect;
}
#define TC(x) do {if (!(x)) { t_error=__LINE__;goto out; }} while(0)
static void test_bridge(void *arg)
{
    while (!ml_started) msleep(100);
    msleep(1500);
    uint32_t size=0;
    TC(!FIO_GetFileSize(SLPKG,&size) && size && size<=SL_FILE_MAX);
    t_size=size;
    TC(t_call(1,0,0,0,PTP_RC_OK));
    t_step=1;
    while (!sl_access) msleep(100);
    msleep(300);
    TC(t_call(1,0,0,0,PTP_RC_OK));
    TC(t_call(5,0,0,0,SL_DENIED));
    TC(t_call(2,1,0,0,PTP_RC_OK));
    TC(t_call(2,1000,0,0,PTP_RC_OK));
    TC(t_call(2,1001,0,0,PTP_RC_OK));
    TC(t_call(2,1018,0,0,PTP_RC_OK));
    Sha256_Init(&t_hash);
    TC(t_call(3,1,0,17,PTP_RC_OK));
    Sha256_Final(&t_hash,t_sha);
    TC(t_call(1,0,0,0,PTP_RC_OK));
    t_step=2;
    while (sl_access!=2) msleep(100);
    msleep(300);
    TC(t_call(1,0,0,0,PTP_RC_OK));
    TC(t_call(5,0,0,0,PTP_RC_OK));
    t_source=FIO_OpenFile(SLPKG,O_RDONLY|O_SYNC);
    TC(t_source);
    t_step=3;
    for (unsigned i=0;i<size;)
    {
        unsigned n=MIN(size-i,SL_PACKET);
        TC(t_call(4,size,i,n,PTP_RC_OK));
        t_pos=i+=n;
        ++t_chunks;
        msleep(15);
    }
    FIO_CloseFile(t_source);t_source=0;
    TC(t_call(2,1019,0,0,PTP_RC_OK));
    Sha256_Init(&t_hash);
    t_step=4;
    for (unsigned i=0;i<size;)
    {
        unsigned n=MIN(size-i,SL_PACKET);
        TC(t_call(3,1019,i,n,PTP_RC_OK));
        i+=n;
        msleep(15);
    }
    Sha256_Final(&t_hash,t_sha);
    TC(t_call(1,0,0,0,PTP_RC_OK));
    t_step=5;
out:
    if (t_source) FIO_CloseFile(t_source);
}
TASK_CREATE("USB_fixture",test_bridge,0,0x1d,0x3000);
#undef TC
