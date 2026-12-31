/* SPDX-License-Identifier: GPL-2.0-or-later
 * One bounded, synchronous transfer per vendor transaction. No host path
 * names, menu controls, memory access commands or unattended installation.
 */
#define SL_DENIED   0x200fu
#define SL_BUSY     0x2019u
#define SL_INVALID  0x201du

static const char *sl_path(unsigned id,char path[32])
{
    if (id>=1 && id<=8)
        snprintf(path,32,"ML/FILM/S28%s.LOG",
                 ((const char *[]){"","A","B","C","D","E","F","G"})[id-1]);
    else if (id>=100 && id<200)
        snprintf(path,32,"CRASH%02d.LOG",id-100);
    else if (id>=200 && id<300)
        snprintf(path,32,"ML/LOGS/JP%06d.BIN",id-200);
    else if (id>=1000 && id<1064)
        return sl_target(id);
    else return NULL;
    return path;
}
static int sl_grant(unsigned token,unsigned minimum)
{
    return token && token==sl_epoch && sl_mode(get_ms_clock())>=minimum &&
           !lab_stopping();
}
static int sl_send(struct ptp_context *ctx,void *buf,unsigned len)
{
    return ctx->send_data && len && !ctx->send_data(ctx->handle,buf,len,len,0,0,0)
           ? PTP_RC_OK:PTP_RC_ERROR;
}
static int sl_read(struct ptp_context *ctx,unsigned cmd,unsigned id,unsigned off,
                   unsigned len,unsigned token,void *buf)
{
    char path[32];
    const char *file=sl_path(id,path);
    if (!file) return SL_INVALID;
    uint32_t size=0;
    int exists=FIO_GetFileSize(file,&size)==0;
    if (!sl_grant(token,1) || sl_busy()) return SL_BUSY;
    if (cmd==2)
    {
        snprintf(buf,SL_JSON,"{\"size\":%d,\"exists\":%d}",exists?size:0,exists);
        return sl_send(ctx,buf,strlen(buf));
    }
    if (!exists || size>SL_FILE_MAX || off>size || len>size-off) return SL_INVALID;
    FILE *fp=FIO_OpenFile(file,O_RDONLY|O_SYNC);
    if (!fp) return PTP_RC_ERROR;
    int ok=(!off || FIO_SeekSkipFile(fp,off,SEEK_SET)==off) &&
           sl_grant(token,1) && !sl_busy() && FIO_ReadFile(fp,buf,len)==(int)len;
    FIO_CloseFile(fp);
    if (!ok || !sl_grant(token,1) || sl_busy() || !lab_sized(file,size))
        return PTP_RC_ERROR;
    return sl_send(ctx,buf,len);
}
static unsigned sl_request(struct ptp_context *ctx,unsigned cmd,unsigned id,
                           unsigned off,unsigned len,unsigned token)
{
    if (cmd<1 || cmd>5) return PTP_RC_ParameterNotSupported;
    if ((cmd==1 && (id || token)) || (cmd==5 && id)) return SL_INVALID;
    if (cmd==3 || cmd==4)
    {
        if (!len || len>SL_PACKET || off>SL_FILE_MAX) return SL_INVALID;
        if (cmd==4 && (id>SL_FILE_MAX || off>id || len>id-off)) return SL_INVALID;
    }
    else if (off || len) return SL_INVALID;

    if (cmd!=1)
    {
        if (!sl_grant(token,cmd>=4?2:1)) return SL_DENIED;
        if (sl_busy()) return SL_BUSY;
        if (cmd==5) return sl_receive(5,0,0,0,NULL)?PTP_RC_OK:PTP_RC_ERROR;
    }
    /* No shooting-pool fallback, no large stack or persistent buffers. */
    void *buf=__mem_malloc(len?len:SL_JSON,MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__);
    if (!buf) return SL_BUSY;
    unsigned rc=PTP_RC_ERROR;
    if (cmd==1)
    {
        if (sl_json(buf)>0 && !lab_stopping()) rc=sl_send(ctx,buf,strlen(buf));
    }
    else if (cmd<=3)
    {
        if (sl_grant(token,1) && !sl_busy()) rc=sl_read(ctx,cmd,id,off,len,token,buf);
    }
    else if (ctx->get_data_size && ctx->recv_data &&
             ctx->get_data_size(ctx->handle)==(int)len &&
             !ctx->recv_data(ctx->handle,buf,len,0,0))
    {
        /* A receive can block. Recheck the grant and operating state after
         * the final byte, before the updater may touch its staging file. */
        if (!sl_grant(token,2)) rc=SL_DENIED;
        else if (sl_busy()) rc=SL_BUSY;
        else if (sl_receive(4,id,off,len,buf)) rc=PTP_RC_OK;
    }
    __mem_free(buf);
    return rc;
}
PTP_HANDLER(0x9997,0)
{
    if (!context || !context->send_resp) return 0;
    struct ptp_msg msg={.id=SL_BUSY,.session=session,.transaction=transaction};
    int ours=opcode==SL_PTP_OP && !lab_stopping() && sl_claim();
    if (ours)
        msg.id=sl_request(context,param1,param2,param3,param4,param5);
    context->send_resp(context->handle,&msg);
    if (ours) sl_release();
    return 0;
}

#ifndef CONFIG_PTP
/* The standard PTP dispatcher is not linked in the 700D build. Only
 * register our own operation. Leave CHDK and ML debug handlers disabled. */
static volatile unsigned sl_registration;
static void sl_register(void *unused)
{
    struct ptp_handler *h=&__ptp_handler_0x9997;
    sl_registration=ptp_register_handler(h->id,h->handler,h->priv);
}
INIT_FUNC("Studio USB",sl_register);
#endif
