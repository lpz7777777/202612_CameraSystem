/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host test only. Both host opens are read-only. Every operation in the
 * production CR2 path below addresses a private array of four memory files.
 * From the project root under WSL:
 *   gcc -O2 -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined \
 *     -no-pie firmware/s20/test_preview_faults.c -o /tmp/test-preview-s20
 *   /tmp/test-preview-s20
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"Line %d: %s\n",__LINE__,#x); exit(1); } } while (0)
#define MIN(a,b) ((a)<(b)?(a):(b))
enum { RAW, JPEG, BACK, TMP, FILES };
enum { ST_RT_LAB=1, MEM_DMA=2, MEM_LAB_PIN=4 };
enum fault {
    SUCCESS, SPACE, NOMEM, WRITE_SHORT, READ_SHORT, VERIFY_SHORT, BAD_RAW, BAD_JPEG,
    CANCEL_WRITE, CANCEL_VERIFY, CANCEL_COMMIT, BAD_SUM, CHANGED_HEAD,
    BACKUP_EXISTS, TMP_EXISTS, FAIL_MOVE, FAIL_INSTALL, FAIL_RESTORE, POWER_GAP
};
static const char *name[FILES]={
    "B:/DCIM/100CANON/IMG_3089.CR2","B:/DCIM/100CANON/IMG_3089.JPG",
    "ML/FILM/BACKUP/100CANON/IMG_3089.CR2","ML/FILM/OUT/100CANON/IMG_3089.TMP"
};
struct memfile { unsigned char *data; unsigned len,pos; int opened,writing; };
struct lab_request { const char *path; unsigned token; };
struct card_info { int free_space_raw,cluster_size; };
static struct card_info card;
static struct memfile files[FILES],original,graded;
static enum fault fault;
static unsigned char *candidate;
static unsigned limit,allocated,renames,progress_time,hash,raw_hash;
static int inject,stopped,cancelled,lab_wait,cr_progress;
static int studio_lab_auto=1,studio_lab_raw=1;

static struct memfile load(const char *path)
{
    FILE *f=fopen(path,"rb");
    CHECK(f && !fseek(f,0,SEEK_END));
    long n=ftell(f);
    CHECK(n>0 && n<=64*1024*1024);
    rewind(f);
    struct memfile m={.data=malloc((unsigned)n),.len=(unsigned)n};
    CHECK(m.data && fread(m.data,1,n,f)==(unsigned)n);
    fclose(f);
    return m;
}

static struct memfile *lookup(const char *path)
{
    for (int i=0;i<FILES;i++) if (!strcmp(name[i],path)) return files+i;
    CHECK(0);
    return NULL;
}

static int lab_exists(const char *path) { return lookup(path)->data!=NULL; }
static int lab_sized(const char *path,unsigned length)
{
    return lab_exists(path) && lookup(path)->len==length;
}
static int FIO_GetFileSize(const char *path,uint32_t *size)
{
    *size=lookup(path)->len;
    return !lab_exists(path);
}
static struct memfile *FIO_OpenFile(const char *path,int flags)
{
    struct memfile *f=lookup(path);
    CHECK(flags==(O_RDONLY|O_SYNC) && !f->opened);
    if (!f->data) return NULL;
    f->opened=1; f->pos=0;
    return f;
}
static struct memfile *FIO_CreateFile(const char *path)
{
    struct memfile *f=lookup(path);
    CHECK(f==files+TMP && !f->data);
    *f=(struct memfile){.data=candidate,.opened=1,.writing=1};
    return f;
}
static unsigned FIO_SeekSkipFile(struct memfile *f,unsigned off,int whence)
{
    CHECK(f->opened && !f->writing && whence==SEEK_SET && off<=f->len);
    return f->pos=off;
}
static int FIO_ReadFile(struct memfile *f,unsigned char *dst,unsigned n)
{
    CHECK(f->opened && !f->writing && n<=f->len-f->pos && n);
    if ((fault==READ_SHORT && f==files+RAW && files[TMP].writing && f->pos>=8192) ||
        (fault==VERIFY_SHORT && f==files+TMP && f->pos>=8192))
    { n--; inject++; }
    memcpy(dst,f->data+f->pos,n);
    if ((fault==BAD_RAW && f==files+TMP && f->pos>=8192) ||
        (fault==BAD_JPEG && f==files+TMP && f->pos>original.len+8192) ||
        (fault==CHANGED_HEAD && lab_wait==0 && f==files+RAW && files[TMP].data &&
         files[TMP].pos==files[TMP].len && !files[TMP].opened && n==4096))
    { dst[n/2]^=1; inject++; }
    f->pos+=n;
    return (int)n;
}
static int FIO_WriteFile(struct memfile *f,const unsigned char *src,unsigned n)
{
    CHECK(f==files+TMP && f->opened && f->writing && f->data==candidate);
    CHECK(n && f->pos+n<=original.len+graded.len+4);
    if (fault==WRITE_SHORT && f->pos>=8192) { n--; inject++; }
    memcpy(f->data+f->pos,src,n);
    f->len=f->pos+=n;
    return (int)n;
}
static void FIO_CloseFile(struct memfile *f)
{
    CHECK(f->opened); f->writing=f->opened=0;
}
static void FIO_RenameFile(const char *from,const char *to)
{
    struct memfile *a=lookup(from),*b=lookup(to);
    CHECK(a->data && !b->data && !a->opened && !b->opened);
    CHECK((a==files+RAW && b==files+BACK) ||
          ((a==files+TMP || a==files+BACK) && b==files+RAW));
    ++renames;
    if ((fault==FAIL_MOVE && renames==1) ||
        (fault==FAIL_INSTALL && renames==2) || (fault==FAIL_RESTORE && renames>=2))
    { ++inject; return; }
    *b=*a; *a=(struct memfile){0};
    if (fault==POWER_GAP && renames==1) { stopped=1; ++inject; }
}
static void FIO_RemoveFile(const char *path)
{
    struct memfile *f=lookup(path);
    CHECK(f==files+TMP && !f->opened && f->data==candidate);
    *f=(struct memfile){0};
}
static int is_dir(const char *path) { CHECK(!strcmp(path,"ML/FILM/OUT/100CANON")); return 1; }
static void FIO_CreateDirectory(const char *path) { (void)path; CHECK(0); }
static int lab_stopping(void) { return stopped; }
static int lab_abort(unsigned token) { CHECK(token==7);return stopped || cancelled; }
static int lab_pause(unsigned token,int commit)
{
    struct memfile *t=files+TMP;
    if ((fault==CANCEL_WRITE && t->writing && t->pos>=8192) ||
        (fault==CANCEL_VERIFY && t->opened && !t->writing && t->pos>=8192) ||
        (fault==CANCEL_COMMIT && commit))
    { ++inject; cancelled=1; }
    return !lab_abort(token);
}
static int rt_can_develop(int commit) { CHECK(commit);return 1; }
static struct card_info *get_ml_card(void) { return &card; }
static struct card_info *get_shooting_card(void) { return &card; }
static void lab_discard_spare(void) {}
static void powersave_prolong(void) {}
static unsigned get_ms_clock(void) { return progress_time+=4; }
static unsigned lab_sum(unsigned sum,const unsigned char *p,unsigned n)
{
    while (n--) sum=(sum^*p++)*16777619u;
    return sum;
}
static void *studio_rt_alloc(int role,unsigned n,int flags)
{
    CHECK(role==ST_RT_LAB && flags==(MEM_DMA|MEM_LAB_PIN));
    if (n>limit*2 || fault==NOMEM) return NULL;
    allocated=n/2;
    return malloc(n);
}

#define FILE struct memfile
#include "cr2_preview.inc"
#undef FILE

static void check_candidate(unsigned slot)
{
    const unsigned char *jpg=graded.data,*raw=original.data,*next=files[slot].data;
    CHECK(next==candidate && files[BACK].data==raw && files[BACK].len==original.len);
    unsigned pos=(original.len+3)&~3u,skip=2;
    while (jpg[skip]==255 && (jpg[skip+1]&240)==224)
        skip+=2+256*jpg[skip+2]+jpg[skip+3];
    unsigned extent=graded.len-skip+2;
    CHECK(files[slot].len==pos+extent && cr_lay_u32(next+98)==pos && cr_lay_u32(next+122)==extent);
    CHECK(!memcmp(raw,next,98) && !memcmp(raw+102,next+102,20) &&
          !memcmp(raw+126,next+126,original.len-126));
    for (unsigned i=original.len;i<pos;i++) CHECK(!next[i]);
    CHECK(next[pos]==255 && next[pos+1]==216);
    CHECK(!memcmp(next+pos+2,jpg+skip,graded.len-skip));
}

static void one(enum fault mode,unsigned cap,int expected,const char *label)
{
    fault=mode;limit=cap;
    allocated=renames=progress_time=0;
    inject=stopped=cancelled=lab_wait=cr_progress=0;
    card=(struct card_info){.free_space_raw=mode==SPACE?1:40960,.cluster_size=16384};
    files[RAW]=original; files[JPEG]=graded;
    unsigned char sentinel=0x6d;
    files[BACK]=(struct memfile){.data=mode==BACKUP_EXISTS?&sentinel:NULL};
    files[TMP]=(struct memfile){.data=mode==TMP_EXISTS?&sentinel:NULL};
    struct lab_request job={name[JPEG],7};
    int result=cr_develop(&job,name[RAW],graded.len,hash^(mode==BAD_SUM));
    printf("%s: %d, %u renames, %u KiB\n",label,result,renames,allocated/1024);
    CHECK(result==expected);
    if (mode==SUCCESS) CHECK(allocated==cap);
    if (mode!=SPACE && mode!=NOMEM && mode!=SUCCESS && mode!=BAD_SUM &&
        mode!=BACKUP_EXISTS && mode!=TMP_EXISTS) CHECK(inject);
    for (int i=0;i<FILES;i++) CHECK(!files[i].opened);
    CHECK(files[JPEG].data==graded.data && files[JPEG].len==graded.len && sentinel==0x6d);
    if (result==CR_SAVED) { CHECK(renames==2); check_candidate(RAW); }
    else if (result==CR_RECOVER)
    {
        CHECK(!files[RAW].data && renames==(mode==POWER_GAP?1u:3u));
        check_candidate(TMP);
    }
    else
    {
        CHECK(files[RAW].data==original.data && files[RAW].len==original.len);
        CHECK(files[BACK].data==(mode==BACKUP_EXISTS?&sentinel:NULL));
        CHECK(renames==(mode==FAIL_MOVE?1u:mode==FAIL_INSTALL?3u:0u));
    }
    if (result!=CR_RECOVER) CHECK(files[TMP].data==(mode==TMP_EXISTS?&sentinel:NULL));
}

int main(void)
{
    original=load("private/camera/s15-new/DCIM/100CANON/IMG_3089.CR2");
    graded=load("private/camera/s15-new/DCIM/100CANON/IMG_3089.JPG");
    CHECK(original.len==29204333 && graded.len==9184672);
    candidate=malloc(original.len+graded.len+4); CHECK(candidate);
    hash=lab_sum(2166136261u,graded.data,graded.len);
    raw_hash=lab_sum(2166136261u,original.data,original.len);
    for (unsigned i=8192;i<=65536;i*=2) one(SUCCESS,i,CR_SAVED,"SUCCESS");
#define TEST(f,r) one(f,16384,r,#f)
    TEST(SPACE,CR_SPACE); TEST(NOMEM,CR_MEMORY);
    TEST(WRITE_SHORT,CR_IO); TEST(READ_SHORT,CR_IO); TEST(VERIFY_SHORT,CR_VERIFY);
    TEST(BAD_RAW,CR_VERIFY); TEST(BAD_JPEG,CR_VERIFY); TEST(BAD_SUM,CR_VERIFY);
    TEST(CANCEL_WRITE,CR_CHANGED); TEST(CANCEL_VERIFY,CR_CHANGED); TEST(CANCEL_COMMIT,CR_CHANGED);
    TEST(CHANGED_HEAD,CR_CHANGED); TEST(BACKUP_EXISTS,CR_COLLISION); TEST(TMP_EXISTS,CR_COLLISION);
    TEST(FAIL_MOVE,CR_MOVE); TEST(FAIL_INSTALL,CR_RESTORED);
    TEST(FAIL_RESTORE,CR_RECOVER); TEST(POWER_GAP,CR_RECOVER);
    CHECK(hash==lab_sum(2166136261u,graded.data,graded.len));
    CHECK(raw_hash==lab_sum(2166136261u,original.data,original.len));
    free(graded.data); free(original.data); free(candidate);
    puts("PASS in-memory 3089 preview, four buffer sizes and 18 fault paths");
    return 0;
}
