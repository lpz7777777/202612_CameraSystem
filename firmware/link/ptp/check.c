/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only ABI, fault injection and lifecycle checks. No USB or card I/O. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <fcntl.h>
#define _dryos_h_
#define SIZE_CHECK_STRUCT(n,s) _Static_assert(sizeof(struct n)==(s),"ABI")
#include "ptp.h"
#define SL_HOST_TEST
#define INIT_FUNC(name,func)
#define MENU_SELECT_FUNC(f) void f(void *priv,int delta)
#define MENU_UPDATE_FUNC(f) void f(void *entry,char *info)
#define MENU_SET_VALUE(fmt,s) snprintf(info,16,fmt,s)
#define MENU_SET_ICON(...) ((void)0)
#define IT_ACTION 3
struct menu_entry {
 const char *name;
 void (*select)(void *,int);
 void (*update)(void *,char *);
 int icon_type;
 const char *help;
};
static int lab_shooting,lab_running,studio_film_busy,lab_publishing,sensor_cleaning;
static int RECORDING,lv,LV_PAUSED,PLAY_OR_QR_MODE,CURRENT_GUI_MODE;
enum {GUIMODE_PLAY=1,MEM_DMA=1,MEM_LAB_PIN=16};
static int lab_paused,job_user_pause,studio_lab_state,studio_lab_progress,lab_error;
static int battery_level_bars=2,card_ok=1,menu_shown=1,sl_set_key,stopping;
static unsigned lab_job_done,lab_done_ms,lab_head,lab_tail,cr_progress;
static unsigned studio_lab_play_drops,studio_lab_play_resumes,studio_lab_play_refused;
static struct {unsigned dec,grade,enc;} lab_diag;
static struct {unsigned job_state;} lens_info;
static unsigned clock_ms,critical,receipts,staged,received,response,replies;
static int oom,allocs,opened,opens,failed_open,failed_seek,failed_read,bad_size;
static int failed_tx,failed_rx,stall,shutter,interval,movie,sent,file_missing;
static int announced,recv_calls,send_calls,registers,cancel,failed_stage;
static char data[16385],last_path[64];
static const unsigned size=30000;
static unsigned cli(void) {assert(!critical);critical=1;return 7;}
static void sei(unsigned f) {assert(critical && f==7);critical=0;}
static int get_current_task_id(void) {return 41;}
static int gui_menu_shown(void) {return menu_shown;}
static unsigned get_ms_clock(void) {return clock_ms;}
static int q_allowed(void) {return !stopping && card_ok;}
static int lab_stopping(void) {return stopping;}
static int get_halfshutter_pressed(void) {return shutter;}
static int is_intervalometer_running(void) {return interval;}
static int is_movie_mode(void) {return movie;}
static int studio_film_current_id(void) {return 1;}
static int lab_busy(void) {return studio_lab_state==1 || studio_lab_state==2;}
static const char *sl_target(unsigned id)
{
 return id==1000?"autoexec.bin":id==1063?"ML/data/shelf.dat":NULL;
}
static unsigned sl_received(void) {return staged;}
static int sl_receive(unsigned cmd,unsigned total,unsigned off,unsigned length,const void *src)
{
 assert(!critical);
 if (failed_stage) return 0;
 if (cmd==5) {assert(!(total|off|length) && !src);staged=0;return 1;}
 assert(cmd==4 && src && total>=off && length<=total-off && length<=16384 && off==staged);
 const unsigned char *buf=src;
 for (unsigned i=0;i<length;i++) assert(buf[i]==(unsigned char)i);
 staged+=length;receipts++;
 return 1;
}
static void *__mem_malloc(unsigned n,unsigned flags,const char *file,int line)
{
 assert(!critical && !allocs && n && n<=16384 && flags==(MEM_DMA|MEM_LAB_PIN));
 if (oom) return NULL;
 allocs++;
 return malloc(n);
}
static void __mem_free(void *p) {assert(allocs==1 && !critical && p);allocs--;free(p);}
static int FIO_GetFileSize(const char *name,uint32_t *n)
{
 assert(!critical && name && strlen(name)<sizeof(last_path));strcpy(last_path,name);
 *n=size;return file_missing;
}
static FILE *FIO_OpenFile(const char *name,int mode)
{
 assert(!critical && !opened && !strcmp(last_path,name) && mode==(O_RDONLY|O_SYNC));
 if (failed_open) return NULL;
 opened=1;opens++;return stdin;
}
static void FIO_CloseFile(FILE *fp) {assert(!critical && opened==1 && fp==stdin);opened--;}
static int64_t FIO_SeekSkipFile(FILE *fp,int64_t offset,int whence)
{
 assert(!critical && opened && fp==stdin && whence==SEEK_SET);
 return failed_seek?-1:offset;
}
static int FIO_ReadFile(FILE *fp,void *ptr,size_t n)
{
 assert(!critical && opened && fp==stdin && n<=16384);
 memset(ptr,0x69,n);
 if (stall==3) lab_shooting=1;
 return failed_read?(int)n-1:(int)n;
}
static int lab_sized(const char *name,unsigned n)
{
 assert(!opened && !strcmp(name,last_path));return !bad_size && n==size;
}
static int tx(struct ptp_handle *h,void *p,int n,int total,int a,int b,int c)
{
 assert(!critical && !opened && p && n==total && n>0 && n<=16384);
 memcpy(data,p,n);data[n]=0;sent=n;send_calls++;
 return failed_tx;
}
static int announce(struct ptp_handle *h) {assert(!critical);return announced;}
static int resp(struct ptp_handle *h,struct ptp_msg *m)
{
 assert(!critical && !opened && !allocs && m->session==42 && m->transaction==17 && !m->param_count);
 response=m->id;replies++;return 0;
}
uint32_t ptp_register_handler(uint32_t op,int (*fn)(void *,struct ptp_context *,void *,void *),void *priv)
{
 assert(op==0x9997 && fn && !priv);registers++;return 0;
}
#include "studio_link.inc"
static int rx(struct ptp_handle *h,void *ptr,size_t len,void (*cb)(void *,int),void *ctx)
{
 assert(!critical && ptr && !cb && !ctx && announced==(int)len && len>0 && len<=SL_PACKET);
 assert(!sl_claim());
 unsigned char *p=ptr;
 for (unsigned i=0;i<len;i++) p[i]=(unsigned char)i;
 recv_calls++;received+=len;
 if (stall==1) clock_ms+=SL_LEASE_MS;
 if (stall==2) lab_shooting=1;
 if (cancel) sl_toggle(0,1);
 return failed_rx;
}
static struct ptp_context ctx={.send_data=tx,.recv_data=rx,.get_data_size=announce,.send_resp=resp};
static void request(unsigned cmd,unsigned file,unsigned off,unsigned len,unsigned token,unsigned expected)
{
 unsigned before=replies;
 response=sent=0;
 ptp_handler_0x9997(NULL,&ctx,SL_PTP_OP,42,17,cmd,file,off,len,token);
 if (response!=expected) fprintf(stderr,"op %u file %u: %x expected %x\n",cmd,file,response,expected);
 assert(replies==before+1 && response==expected && !allocs && !critical && !opened);
 if (response!=PTP_RC_OK && !failed_tx) assert(!sent);
}
#define ASK(cmd,file,off,len,result) request(cmd,file,off,len,sl_epoch,result)
static void meta(unsigned i,const char *p)
{
 ASK(2,i,0,0,PTP_RC_OK);assert(!strcmp(p,last_path) && !strcmp(data,"{\"size\":30000,\"exists\":1}"));
}
int main(void)
{
 sl_register(NULL);assert(registers==1 && !sl_registration);
 char label[16];
 sl_show(NULL,label);assert(!strcmp(label,"OFF"));
 assert(studio_link_menu[0].select==sl_toggle);
 request(1,0,0,0,0,PTP_RC_OK);puts(data);
 assert(!strcmp(data,"{\"magic\":\"SLK1\",\"build\":\"S29.2\",\"token\":0,\"write\":0}"));
 request(4,8,0,8,0,SL_DENIED);
 request(2,1,0,0,1,SL_DENIED);
 sl_toggle(NULL,1);assert(!sl_access);
 sl_set_key=42;sl_toggle(NULL,1);assert(!sl_access);
 menu_shown=0;sl_set_key=41;sl_toggle(NULL,1);assert(!sl_access);
 menu_shown=1;clock_ms=100;
 sl_toggle(NULL,1);assert(sl_access==1);
 sl_show(NULL,label);assert(!strcmp(label,"Read"));
 unsigned old=sl_epoch;
 lab_diag.dec=12345000;lab_diag.grade=6789000;lab_diag.enc=987000;
 request(1,0,0,0,0,PTP_RC_OK);puts(data);
 assert(strstr(data,"\"write\":0") && strstr(data,"\"dec_ms\":12345"));
 request(1,0,0,0,sl_epoch,SL_INVALID);
 request(3,1,0,8,0,SL_DENIED);
 request(3,1,0,8,sl_epoch+1,SL_DENIED);
 ASK(4,8,0,8,SL_DENIED);ASK(5,0,0,0,SL_DENIED);
 meta(1,"ML/FILM/S28.LOG");meta(2,"ML/FILM/S28A.LOG");meta(8,"ML/FILM/S28G.LOG");
 meta(100,"CRASH00.LOG");meta(199,"CRASH99.LOG");
 meta(200,"ML/LOGS/JP000000.BIN");meta(299,"ML/LOGS/JP000099.BIN");
 meta(1000,"autoexec.bin");meta(1063,"ML/data/shelf.dat");
 unsigned invalid[]={0,9,99,300,999,1001,1064,0xffffffff};
 for (unsigned i=0;i<sizeof(invalid)/sizeof(*invalid);i++)
 {
    ASK(2,invalid[i],0,0,SL_INVALID);ASK(3,invalid[i],0,1,SL_INVALID);
 }
 file_missing=1;ASK(2,1,0,0,PTP_RC_OK);assert(!strcmp(data,"{\"size\":0,\"exists\":0}"));
 ASK(3,1,0,1,SL_INVALID);file_missing=0;
 ASK(3,1,0,0,SL_INVALID);ASK(3,1,0,SL_PACKET+1,SL_INVALID);
 ASK(3,1,0xffffffff,2,SL_INVALID);ASK(3,1,size,1,SL_INVALID);
 ASK(3,1,size-2,3,SL_INVALID);ASK(3,1,0,SL_PACKET,PTP_RC_OK);
 assert(sent==SL_PACKET && data[900]==0x69);
 ASK(3,1,size-1,1,PTP_RC_OK);assert(sent==1);
 int *fio[]={&failed_open,&failed_seek,&failed_read,&bad_size,&failed_tx};
 for(unsigned i=0;i<sizeof(fio)/sizeof(*fio);i++) {*fio[i]=1;ASK(3,1,7,17,PTP_RC_ERROR);*fio[i]=0;}
 stall=3;ASK(3,1,7,17,PTP_RC_ERROR);stall=lab_shooting=0;
 int *blocked[]={&lab_running,&lab_shooting,&studio_film_busy,&lab_publishing,&sensor_cleaning,
                 &RECORDING,&lv,&LV_PAUSED,&PLAY_OR_QR_MODE,&CURRENT_GUI_MODE,&shutter,&interval,&movie};
 for(unsigned i=0;i<sizeof(blocked)/sizeof(*blocked);i++) {
    *blocked[i]=1;ASK(3,1,1,1,SL_BUSY);
    request(1,0,0,0,0,PTP_RC_OK);assert(strstr(data,"\"busy\":1"));*blocked[i]=0;
 }
 card_ok=0;ASK(2,1,0,0,SL_BUSY);card_ok=1;
 lab_tail=1;ASK(2,1,0,0,SL_BUSY);lab_head=1;
 lens_info.job_state=1;ASK(2,1,0,0,SL_BUSY);lens_info.job_state=0;
 studio_lab_state=2;ASK(2,1,0,0,SL_BUSY);studio_lab_state=0;
 lab_job_done=1;lab_done_ms=clock_ms;clock_ms+=3499;ASK(2,1,0,0,SL_BUSY);
 clock_ms++;ASK(2,1,0,0,PTP_RC_OK);
 oom=1;ASK(3,1,1,2,SL_BUSY);request(1,0,0,0,0,SL_BUSY);oom=0;
 sl_toggle(0,1);assert(sl_access==2);
 sl_show(NULL,label);assert(!strcmp(label,"Upload"));
 request(1,0,0,0,0,PTP_RC_OK);puts(data);
 request(4,2,0,2,old,SL_DENIED);
 ASK(0,0,0,0,PTP_RC_ParameterNotSupported);ASK(6,0,0,0,PTP_RC_ParameterNotSupported);
 ASK(4,SL_FILE_MAX+1,0,1,SL_INVALID);
 ASK(4,SL_FILE_MAX,SL_FILE_MAX-1,2,SL_INVALID);
 ASK(4,4,0xffffffff,10,SL_INVALID);
 ASK(4,4,0,0,SL_INVALID);ASK(4,SL_PACKET+1,0,SL_PACKET+1,SL_INVALID);
 announced=-1;ASK(4,8,0,8,PTP_RC_ERROR);assert(!recv_calls);
 announced=9;ASK(4,8,0,8,PTP_RC_ERROR);assert(!recv_calls);
 announced=8;failed_rx=1;ASK(4,8,0,8,PTP_RC_ERROR);assert(!receipts);failed_rx=0;
 failed_stage=1;ASK(4,8,0,8,PTP_RC_ERROR);assert(!receipts);failed_stage=0;
 stall=2;ASK(4,8,0,8,SL_BUSY);lab_shooting=stall=0;assert(!receipts);
 announced=SL_PACKET;ASK(4,SL_PACKET+3,0,SL_PACKET,PTP_RC_OK);
 announced=3;ASK(4,SL_PACKET+3,SL_PACKET,3,PTP_RC_OK);
 assert(receipts==2 && staged==SL_PACKET+3);
 ASK(5,0,1,0,SL_INVALID);ASK(5,1,0,0,SL_INVALID);
 ASK(5,0,0,0,PTP_RC_OK);assert(!staged);
 assert(sl_claim());request(1,0,0,0,0,SL_BUSY);assert(sl_held);sl_release();
 cancel=1;ASK(4,3,0,3,SL_DENIED);assert(!sl_access);cancel=0;
 sl_toggle(0,1);sl_toggle(0,1);stall=1;ASK(4,3,0,3,SL_DENIED);assert(!sl_access && !staged);stall=0;
 clock_ms=0xfffffff0;sl_toggle(0,1);clock_ms+=SL_LEASE_MS-1;
 ASK(2,1,0,0,PTP_RC_OK);clock_ms++;ASK(2,1,0,0,SL_DENIED);
 sl_toggle(0,1);sl_toggle(0,1);sl_toggle(0,1);assert(!sl_access);
 stopping=1;request(1,0,0,0,0,SL_BUSY);
 printf("PASS %u PTP requests; %d file opens, %d sends, %d receives, %u accepted writes, no retained handles\n",
        replies,opens,send_calls,recv_calls,receipts);
}
