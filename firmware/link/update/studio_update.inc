/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D / dryos. PTP may only append to one private staging file.
 * Only the local physical SET path can start a check or installation.
 */
#include "slhash/Sha256.h"
#define SL_DIR "B:/ML/LINK"
#define SL_PACKAGE SL_DIR "/INBOX.PKG"
#define SL_MAX_BYTES 4194304u
#define SL_BLOCK 8192u
#define SL_ITEMS 40
static int sl_busy(void);
static int sl_claim(void);
static void sl_release(void);
static void sl_disable(void);
static const char *sl_target(unsigned id)
{
    static const char *const path[]={
#include "sl_paths.inc"
    };
    if (id==1019) return SL_PACKAGE;  /* readback only */
    return id>=1000 && id-1000<COUNT(path) ? path[id-1000] : NULL;
}
static volatile unsigned sl_rx,sl_total,sl_state,sl_stamp,sl_complete;
static unsigned char sl_code[32];
static unsigned sl_received(void) {return sl_rx;}
static int sl_card(void)
{
    return q_allowed() && get_ml_card()->drive_letter &&
           get_ml_card()->drive_letter[0]=='B';
}
static int sl_receive(unsigned cmd,unsigned total,unsigned off,unsigned len,const void *data)
{
    if (!sl_card() || sl_busy() || sl_complete || q_review || battery_level_bars<2) return 0;
    if (!is_dir(SL_DIR)) FIO_CreateDirectory(SL_DIR);
    if (!is_dir(SL_DIR)) return 0;
    if (cmd==5)
    {
        if (!lab_vacant(SL_PACKAGE))
        {
            uint32_t size;
            if (FIO_GetFileSize(SL_PACKAGE,&size) || size>SL_MAX_BYTES || sl_busy()) return 0;
            FIO_RemoveFile(SL_PACKAGE);
            if (!lab_vacant(SL_PACKAGE)) return 0;
        }
        sl_state=sl_total=sl_rx=0;
        return 1;
    }
    if (cmd!=4 || !data || !len || len>16384 || off>total || len>total-off ||
        total<124 || total>SL_MAX_BYTES || off!=sl_rx || (off && total!=sl_total)) return 0;
    if (!off)
    {
        if (get_free_space_32k(get_ml_card())<512 || len<16 ||
            memcmp(data,"SLU1",4) || !lab_vacant(SL_PACKAGE)) return 0;
        sl_state=0;sl_total=total;
    }
    if (off && !lab_sized(SL_PACKAGE,off)) return 0;
    FILE *f=off?FIO_OpenFile(SL_PACKAGE,O_RDWR|O_SYNC):lab_create_new(SL_PACKAGE);
    if (!f) return 0;
    int ok=(!off || FIO_SeekSkipFile(f,off,SEEK_SET)==off) && !sl_busy() &&
           FIO_WriteFile(f,data,len)==(int)len;
    FIO_CloseFile(f);
    if (!ok || !lab_sized(SL_PACKAGE,off+len)) return 0;
    sl_rx=off+len;
    if (sl_rx==sl_total) sl_state=1;
    return 1;
}
struct sl_record {
    unsigned id,size,old_size;
    unsigned char sha[32],old_sha[32];
};
struct sl_header {
    unsigned tag,model,bytes,count;
    struct sl_record records[SL_ITEMS];
};
typedef char sl_record_check[sizeof(struct sl_record)==76?1:-1];
enum {SL_NONE,SL_LOADED,SL_CHECKING,SL_CHECKED,SL_APPLYING,SL_DONE,SL_BAD,SL_UNSAFE,SL_RECOVER,SL_ROLLED};
static int sl_safe(void)
{
    return sl_card() && !sl_busy() && !q_review && gui_menu_shown() &&
           CURRENT_GUI_MODE==GUIMODE_ML_MENU && !ml_shutdown_requested &&
           battery_level_bars>=2 && !get_halfshutter_pressed() && DISPLAY_IS_ON;
}
static int sl_read_hash(FILE *f,void *buf,unsigned size,CSha256 *hash,FILE *dst)
{
    while (size)
    {
        unsigned n=MIN(size,SL_BLOCK);
        if (!sl_safe() || FIO_ReadFile(f,buf,n)!=(int)n) return 0;
        Sha256_Update(hash,buf,n);
        if (dst && (!sl_safe() || FIO_WriteFile(dst,buf,n)!=(int)n)) return 0;
        size-=n;
    }
    return 1;
}
static int sl_equal(CSha256 *hash,const unsigned char *expected)
{
    unsigned char got[32];
    Sha256_Final(hash,got);
    return !memcmp(got,expected,32);
}
static int sl_hash_path(const char *p,unsigned size,const unsigned char *expected,void *buf)
{
    if (!sl_safe() || !lab_sized(p,size)) return 0;
    FILE *f=FIO_OpenFile(p,O_RDONLY|O_SYNC);
    if (!f) return 0;
    CSha256 hash;Sha256_Init(&hash);
    int ok=sl_read_hash(f,buf,size,&hash,NULL);
    FIO_CloseFile(f);
    return ok && sl_equal(&hash,expected);
}
static int sl_no_tickets(void)
{
    char name[32];
    for (unsigned slot=1;slot<=Q_SLOTS;slot++) for (unsigned n=0;n<2;n++)
    {
        q_name(name,slot,n);
        if (!sl_safe() || !lab_vacant(name)) return 0;
    }
    return 1;
}
static int sl_manifest(FILE *f,struct sl_header *h,unsigned char *buf,unsigned size,int apply)
{
    if (size<124 || size>SL_MAX_BYTES) return 0;
    CSha256 hash;Sha256_Init(&hash);
    if (!sl_read_hash(f,buf,size-32,&hash,NULL) || FIO_ReadFile(f,buf,32)!=32 ||
        !sl_equal(&hash,buf) || (apply && memcmp(sl_code,buf,32))) return 0;
    if (!apply) memcpy(sl_code,buf,32);
    if (FIO_SeekSkipFile(f,0,SEEK_SET)!=0 || FIO_ReadFile(f,h,16)!=16 ||
        h->tag!=0x31554c53u || h->model!=700115 || h->bytes!=size ||
        !h->count || h->count>SL_ITEMS) return 0;
    unsigned table=h->count*sizeof(struct sl_record);
    if (size<48+table || FIO_ReadFile(f,h->records,table)!=(int)table) return 0;
    unsigned remain=size-48-table,prev=1064,boot=0,sym=0,needs_core=0;
    for (unsigned i=0;i<h->count;i++)
    {
        struct sl_record *r=&h->records[i];
        const char *target=sl_target(r->id);
        if (!target || r->id==1019 || r->id>=prev || !r->size || r->size>remain ||
            !r->old_size || r->old_size>SL_MAX_BYTES || r->size>1200000 ||
            !sl_hash_path(target,r->old_size,r->old_sha,buf)) return 0;
        if (r->id==1000) {boot=1;if (r->size<128*1024) return 0;}
        if (r->id==1001) {sym=1;if (r->size<4096) return 0;}
        if (r->id==1003 || (r->id>=1008 && r->id<=1017)) needs_core=1;
        if (r->id>=1008 && r->id<=1017 && r->size!=215686) return 0;
        prev=r->id;remain-=r->size;
    }
    return !remain && boot==sym && (!needs_core || boot);
}
/* Keep one new directory per attempt. Never recycle a backup, including
 * after a brownout. Completed files are published in descending order,
 * symbols just before autoexec.bin. */
static void sl_names(const char *root,unsigned id,char *old,char *next)
{
    snprintf(old,48,"%s/O%04d.BIN",root,id);
    snprintf(next,48,"%s/N%04d.BIN",root,id);
}
static int sl_stage_files(FILE *f,const char *root,struct sl_header *h,void *buf)
{
    if (is_dir(root) || !sl_safe()) return 0;
    if (FIO_CreateDirectory(root) || !is_dir(root)) return 0;
    for (unsigned i=0;i<h->count;i++)
    {
        char old[48],next[48];
        struct sl_record *r=&h->records[i];
        sl_names(root,r->id,old,next);
        if (!sl_safe() || !lab_vacant(old)) return 0;
        FILE *dst=lab_create_new(next);
        if (!dst) return 0;
        CSha256 hash;Sha256_Init(&hash);
        int ok=sl_read_hash(f,buf,r->size,&hash,dst);
        FIO_CloseFile(dst);
        if (!ok || !sl_equal(&hash,r->sha) || !sl_hash_path(next,r->size,r->sha,buf)) return 0;
    }
    return 1;
}
/* lab_vacant strips the trailing slash from a parent. Canon requires
 * the slash when probing the root, used only for this single target. */
static int sl_vacant(const char *name)
{
    if (strcmp(name,"B:/autoexec.bin")) return lab_vacant(name);
    if (!sl_card() || !is_dir("B:/") || lab_exists(name)) return 0;
    FILE *fp=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (fp) {FIO_CloseFile(fp);return 0;}
    return sl_card() && !lab_exists(name);
}
static int sl_move(const char *from,const char *to,unsigned size)
{
    if (!sl_card() || !lab_sized(from,size) || !sl_vacant(to)) return 0;
    FIO_RenameFile(from,to);
    return lab_sized(to,size) && sl_vacant(from);
}
static int sl_commit(const char *root,struct sl_header *h)
{
    unsigned n=0;
    char old[48],next[48];
    for (;n<h->count;n++)
    {
        struct sl_record *r=&h->records[n];
        const char *dst=sl_target(r->id);
        sl_names(root,r->id,old,next);
        if (!sl_safe()) break;
        if (!sl_move(dst,old,r->old_size))
        {
            if (!lab_sized(dst,r->old_size)) return SL_RECOVER;
            break;
        }
        if (!sl_move(next,dst,r->size))
        {
            if (!sl_move(old,dst,r->old_size)) return SL_RECOVER;
            break;
        }
    }
    if (n==h->count) return SL_DONE;
    while(n)
    {
        struct sl_record *r=&h->records[--n];
        const char *dst=sl_target(r->id);
        sl_names(root,r->id,old,next);
        if (!sl_move(dst,next,r->size) || !sl_move(old,dst,r->old_size)) return SL_RECOVER;
    }
    return SL_ROLLED;
}
static unsigned sl_run(int apply,struct sl_header *h,void *buf)
{
    uint32_t size=0;
    if (!sl_safe() || get_free_space_32k(get_ml_card())<384 || !sl_no_tickets()) return SL_UNSAFE;
    if (FIO_GetFileSize(SL_PACKAGE,&size) || !size || size!=sl_rx || size!=sl_total) return SL_BAD;
    FILE *f=FIO_OpenFile(SL_PACKAGE,O_RDONLY|O_SYNC);
    if (!f) return SL_BAD;
    char root[32];
    snprintf(root,sizeof(root),SL_DIR "/U%07x",get_ms_clock()&0xfffffff);
    int ok=sl_manifest(f,h,buf,size,apply);
    if (ok && apply) ok=sl_stage_files(f,root,h,buf);
    FIO_CloseFile(f);
    if (!ok || !sl_safe()) return SL_BAD;
    if (!apply) return SL_CHECKED;
    if (!sl_no_tickets()) return SL_UNSAFE;
    return sl_commit(root,h);
}
#ifndef SL_TEST_HOST
static void sl_worker(void *arg)
{
    void *block=__mem_malloc(SL_BLOCK+sizeof(struct sl_header),MEM_DMA|MEM_LAB_PIN,__FILE__,__LINE__);
    unsigned state=block?sl_run(!!arg,(struct sl_header *)((char *)block+SL_BLOCK),block):SL_UNSAFE;
    if (block) __mem_free(block);
    sl_stamp=get_ms_clock();
    if (state==SL_DONE || state==SL_RECOVER) sl_complete=1;
    sl_state=state;
    sl_release();
    menu_redraw();
}
static MENU_SELECT_FUNC(sl_install)
{
    if (!sl_set_key || sl_set_key!=get_current_task_id() || !sl_claim()) return;
    if (sl_complete || !sl_total || sl_rx!=sl_total) {sl_release();return;}
    int apply=sl_state==SL_CHECKED && (unsigned)(get_ms_clock()-sl_stamp)<30000;
    sl_disable(); /* reject all USB grants until the worker has exited */
    if (!sl_safe()) {sl_state=SL_UNSAFE;sl_release();return;}
    sl_state=apply?SL_APPLYING:SL_CHECKING;
    unsigned rc=task_create("LinkUpdate",0x1e,0x3000,sl_worker,(void *)apply);
    if (!rc || (rc&1)) {sl_state=SL_UNSAFE;sl_release();}
}
static MENU_UPDATE_FUNC(sl_install_state)
{
    switch (sl_state)
    {
        case SL_CHECKED:
            if ((unsigned)(get_ms_clock()-sl_stamp)<30000)
                MENU_SET_VALUE("%02x%02x%02x%02x%02x%02x",sl_code[0],sl_code[1],sl_code[2],sl_code[3],sl_code[4],sl_code[5]);
            else MENU_SET_VALUE("Check again");
            break;
        case SL_LOADED: MENU_SET_VALUE("SET: Check");break;
        case SL_DONE: MENU_SET_VALUE("Restart");break;
        case SL_CHECKING: MENU_SET_VALUE("Checking");break;
        case SL_APPLYING: MENU_SET_VALUE("Installing");break;
        case SL_BAD: MENU_SET_VALUE("Invalid");break;
        case SL_UNSAFE: MENU_SET_VALUE("Not ready");break;
        case SL_RECOVER: MENU_SET_VALUE("Use reader!");break;
        case SL_ROLLED: MENU_SET_VALUE("Reverted");break;
        default: MENU_SET_VALUE("No package");
    }
}
static struct menu_entry sl_update_menu[]={
    {.name="USB install",.select=sl_install,.update=sl_install_state,.icon_type=IT_ACTION,
     .help="Check package, compare code, press SET again."}
};
#endif
