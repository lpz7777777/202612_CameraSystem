/* SPDX-License-Identifier: GPL-2.0-or-later
 * POSIX simulation of the real updater on a temporary directory. */
#include <stdio.h>
#include <unistd.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <assert.h>
#define SL_TEST_HOST 1
#define COUNT(x) (sizeof(x)/sizeof(x[0]))
#define MIN(x,y) ((x)<(y)?(x):(y))
#define Q_SLOTS 64
#define DISPLAY_IS_ON 1
#define CURRENT_GUI_MODE 2
#define GUIMODE_ML_MENU 2
static int q_review,ml_shutdown_requested,battery_level_bars=2,busy,moves,fault;
static unsigned ms=10;
static struct {char *drive_letter;} card={"B"};
static int q_allowed(void) {return 1;}
#define get_ml_card() (&card)
static int sl_busy(void) {return busy;}
#define gui_menu_shown() 1
#define get_ms_clock() (++ms)
#define get_halfshutter_pressed() 0
#define get_free_space_32k(c) 1000
#define FIO_RemoveFile unlink
#define FIO_CreateDirectory(p) mkdir(p,0700)
#define FIO_ReadFile(f,b,n) ((int)fread(b,1,n,f))
#define FIO_WriteFile(f,b,n) ((int)fwrite(b,1,n,f))
#define FIO_CloseFile fclose
static int FIO_SeekSkipFile(FILE *f,long o,int wh){return fseek(f,o,wh)?-1:ftell(f);}
static void FIO_RenameFile(const char *a,const char *b)
{
    assert(!strstr(a,"DCIM")&&!strstr(b,"DCIM"));
    if (++moves!=fault)assert(!rename(a,b));
}
static FILE *FIO_OpenFile(const char *p,int flags) {return fopen(p,(flags&O_RDWR)?"rb+":"rb");}
static int FIO_GetFileSize(const char *p,uint32_t *n)
{
    struct stat s;
    if(stat(p,&s)||!S_ISREG(s.st_mode))return -1;
    *n=s.st_size;return 0;
}
static int lab_exists(const char *p){return !access(p,F_OK);}
static int is_dir(const char *p){struct stat s;return !stat(p,&s)&&S_ISDIR(s.st_mode);}
static int lab_sized(const char *p,unsigned n){uint32_t actual;return !FIO_GetFileSize(p,&actual)&&actual==n;}
static int lab_vacant(const char *p){return !lab_exists(p);}
static FILE *lab_create_new(const char *p){return fopen(p,"wbx");}
static void q_name(char *p,unsigned slot,int receipt) {snprintf(p,32,"B:/ML/FILM/Q%07u.%s",slot,receipt?"JOK":"PND");}
#include "studio_update.inc"
int chunk(unsigned cmd,unsigned total,unsigned off,unsigned len,const void *data)
{
    return sl_receive(cmd,total,off,len,data);
}
int attempt(int apply,int failure)
{
    moves=0;fault=failure;
    struct sl_header h;unsigned char buf[SL_BLOCK];
    return sl_run(apply,&h,buf);
}
unsigned received(void){return sl_received();}
/* Volatile updater state disappears at boot, the private inbox stays on disk. */
void power_cycle(void){sl_rx=sl_total=sl_state=sl_stamp=sl_complete=0;memset(sl_code,0,32);}
void get_code(unsigned char *p){memcpy(p,sl_code,32);}
void lock(int reason){busy=reason==1;battery_level_bars=reason==2?1:2;q_review=reason==3;}
