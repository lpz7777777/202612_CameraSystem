/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host test only. Both host opens are read-only. Every operation in the
 * production CR2 path below addresses a private array of memory files and deterministic fault injections.
 * From the project root under WSL:
 *   python3 -B firmware/s21/test_preview_faults.py
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"Line %d: %s\n",__LINE__,#x); exit(1); } } while (0)
#define MIN(a,b) ((a)<(b)?(a):(b))
enum { RAW, JPEG, BACK, TMP, RESTART0, FILES=RESTART0+32 };
enum { ST_RT_LAB=1, MEM_DMA=2, MEM_LAB_PIN=4 };
enum fault {
    SUCCESS, SPACE, NOMEM, WRITE_SHORT, READ_SHORT, VERIFY_SHORT, BAD_RAW, BAD_JPEG,
    CANCEL_WRITE, CANCEL_VERIFY, CANCEL_COMMIT, BAD_SUM, CHANGED_HEAD,
    BACKUP_EXISTS, TMP_EXISTS, FAIL_MOVE, FAIL_INSTALL, FAIL_RESTORE, POWER_GAP,
    BAD_RGB, BAD_HEADER, BAD_RAW_LAST, FRESH_RESTART, SKIP_ONE, SKIP_MANY,
    ALL_USED, RESTART_SHORT, RESTART_BACKUP, RESUME, RESUME_CHANGED, SEEK_FAIL,
    STOP_DURING_READ, STOP_DURING_VERIFY_READ, STOP_BEFORE_VERIFY,
    PLAY_DELETE_RAW, PLAY_DELETE_JPEG, PLAY_DELETE_BOTH,
    PLAY_REPLACE_RAW, PLAY_REPLACE_JPEG
};
static const char *name[FILES]={
    "B:/DCIM/100CANON/IMG_3089.CR2","B:/DCIM/100CANON/IMG_3089.JPG",
    "ML/FILM/BACKUP/100CANON/IMG_3089.CR2","ML/FILM/OUT/100CANON/IMG_3089.TMP"
};
struct memfile { unsigned char *data; unsigned len,pos; int opened,writing; };
struct lab_request { const char *path; unsigned token,restart; };
struct card_info { int free_space_raw,cluster_size; };
static struct card_info card;
static struct memfile files[FILES],original,graded;
static enum fault fault;
static unsigned char *candidate;
static unsigned char *replacement;
static unsigned play_stage;
static struct memfile camera_end[2];
static unsigned active,occupied,swaps,in_resume,commit_now,ticks;
static unsigned old_pos,old_rgb,new_rgb,new_raw,total,vlen;
static unsigned char sentinel=0x6d;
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
    for (int i=0;i<=TMP;i++) if (!strcmp(name[i],path)) return files+i;
    if (strlen(path)==33 && !strncmp(name[TMP],path,30) && path[30]=='R' &&
        path[31]>='0' && path[31]<='3' && path[32]>='0' && path[32]<='9')
    {
        unsigned num=(path[31]-'0')*10+path[32]-'0';
        CHECK(num<32);
        return files+RESTART0+num;
    }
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
    CHECK(!stopped && flags==(O_RDONLY|O_SYNC) && !f->opened);
    if (!f->data) return NULL;
    f->opened=1; f->pos=0;
    return f;
}
static struct memfile *FIO_CreateFile(const char *path)
{
    struct memfile *f=lookup(path);
    CHECK(f==files+active && !f->data);
    *f=(struct memfile){.data=candidate,.opened=1,.writing=1};
    return f;
}
static unsigned FIO_SeekSkipFile(struct memfile *f,unsigned off,int whence)
{
    CHECK(f->opened && !f->writing && whence==SEEK_SET && off<=f->len);
    if (fault==SEEK_FAIL && f==files+RAW && files[active].writing && off==old_rgb)
    { ++inject;return ~0u; }
    return f->pos=off;
}
static int FIO_ReadFile(struct memfile *f,unsigned char *dst,unsigned n)
{
    CHECK(!stopped && f->opened && !f->writing && n<=f->len-f->pos && n);
    if ((fault==READ_SHORT && f==files+RAW && files[active].writing && f->pos>=8192) ||
        (fault==VERIFY_SHORT && f==files+active && f->pos>=8192))
    { n--; inject++; }
    memcpy(dst,f->data+f->pos,n);
    if ((fault==BAD_RAW && f==files+active && f->pos>=new_raw+8192) ||
        (fault==BAD_JPEG && f==files+active && f->pos>=old_pos+8192 && f->pos<new_rgb) ||
        (fault==BAD_RGB && f==files+active && f->pos>=new_rgb && f->pos<new_raw) ||
        (fault==BAD_HEADER && f==files+active && !f->pos) ||
        (fault==RESUME_CHANGED && in_resume && f==files+JPEG && n==4096) ||
        (fault==CHANGED_HEAD && commit_now && lab_wait==0 && f==files+RAW && files[active].data &&
         files[active].pos==files[active].len && !files[active].opened && n==4096))
    { dst[n/2]^=1; inject++; }
    if (fault==BAD_RAW_LAST && f==files+active && f->pos+n==total) { dst[n-1]^=1; inject++; }
    f->pos+=n;
    if (f==files+RAW && files[active].opened && files[active].pos>=8192 &&
        ((fault==STOP_DURING_READ && files[active].writing) ||
         (fault==STOP_DURING_VERIFY_READ && !files[active].writing)))
    { ++inject; stopped=1; }
    return (int)n;
}
static int FIO_WriteFile(struct memfile *f,const unsigned char *src,unsigned n)
{
    CHECK(!stopped && f==files+active && f->opened && f->writing && f->data==candidate);
    CHECK(n && f->pos+n<=original.len+graded.len+4);
    if (n==allocated) CHECK(!(f->pos&511u));
    if ((fault==WRITE_SHORT || fault==RESTART_SHORT) && f->pos>=8192) { n--; inject++; }
    memcpy(f->data+f->pos,src,n);
    f->len=f->pos+=n;
    return (int)n;
}
static void FIO_CloseFile(struct memfile *f)
{
    if (fault==STOP_BEFORE_VERIFY && f==files+active && f->writing && f->pos==total)
    { ++inject; stopped=1; }
    CHECK(f->opened); f->writing=f->opened=0;
}
static void FIO_RenameFile(const char *from,const char *to)
{
    struct memfile *a=lookup(from),*b=lookup(to);
    CHECK(a->data && !b->data && !a->opened && !b->opened);
    CHECK((a==files+RAW && b==files+BACK) ||
          ((a==files+active || a==files+BACK) && b==files+RAW));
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
    CHECK(f==files+active && !f->opened && f->data==candidate);
    *f=(struct memfile){0};
}
static int is_dir(const char *path) { CHECK(!strcmp(path,"ML/FILM/OUT/100CANON")); return 1; }
static void FIO_CreateDirectory(const char *path) { (void)path; CHECK(0); }
static int lab_stopping(void) { return stopped; }
static int lab_abort(unsigned token) { CHECK(token==7);return stopped || cancelled; }
/* Native playback may remove one file, remove the pair, or leave a new
 * image at an existing path. Replace with an equal-size different header. */
static void playback_edit(void)
{
    CHECK(!files[RAW].opened && !files[JPEG].opened && !inject);
    ++inject;
    if (fault==PLAY_DELETE_RAW || fault==PLAY_DELETE_BOTH)
        files[RAW]=(struct memfile){0};
    if (fault==PLAY_DELETE_JPEG || fault==PLAY_DELETE_BOTH)
        files[JPEG]=(struct memfile){0};
    if (fault==PLAY_REPLACE_RAW || fault==PLAY_REPLACE_JPEG)
    {
        struct memfile *f=files+(fault==PLAY_REPLACE_RAW?RAW:JPEG);
        memcpy(replacement,f->data,f->len);
        replacement[2048]^=1;
        f->data=replacement;
    }
    camera_end[RAW]=files[RAW]; camera_end[JPEG]=files[JPEG];
}
static int lab_pause(unsigned token,int commit)
{
    struct memfile *t=files+active;
    if (commit) ++commit_now;
    if (fault>=PLAY_DELETE_RAW && (in_resume || (commit && play_stage==6)))
    {
        playback_edit();
        in_resume=0;
    }
    if (in_resume)
    {
        CHECK(!files[RAW].opened && !files[JPEG].opened);
        if (fault==RESUME) in_resume=0;
    }
    if ((fault==CANCEL_WRITE && t->writing && t->pos>=8192) ||
        (fault==CANCEL_VERIFY && t->opened && !t->writing && t->pos>=8192) ||
        (fault==CANCEL_COMMIT && commit))
    { ++inject; cancelled=1; }
    return !lab_abort(token);
}
static int rt_can_develop(int commit)
{
    if (commit || (fault!=RESUME && fault!=RESUME_CHANGED && fault<PLAY_DELETE_RAW)) return 1;
    struct memfile *f=files+active;
    CHECK(f->opened);
    unsigned stage=(f->writing?0u:3u)+(f->pos>=new_rgb?2u:f->pos>=old_pos?1u:0u);
    if (fault>=PLAY_DELETE_RAW)
    {
        if (!inject && stage==play_stage)
        {
            in_resume=1;
            return 0;
        }
        return 1;
    }
    if (fault==RESUME_CHANGED && stage!=1) return 1;
    if (!(swaps&(1u<<stage)))
    {
        swaps|=1u<<stage;
        ++inject;
        in_resume=1;
        return 0;
    }
    return 1;
}
static struct card_info *get_ml_card(void) { return &card; }
static struct card_info *get_shooting_card(void) { return &card; }
static void lab_discard_spare(void) {}
static void lab_power_tick(unsigned now) { CHECK(now>0 && !stopped); ++ticks; }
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
    CHECK(files[slot].len==total && cr_lay_u32(next+98)==old_pos);
    CHECK(cr_lay_u32(next+122)==vlen && cr_lay_u32(next+71682)==new_rgb);
    CHECK(cr_lay_u32(next+71818)==new_raw && new_raw==new_rgb+1746360u);
    /* Only IFD0 length and the IFD2/3 strip positions may change. */
    CHECK(!memcmp(raw,next,122));
    CHECK(!memcmp(raw+126,next+126,71682-126));
    CHECK(!memcmp(raw+71686,next+71686,71818-71686));
    CHECK(!memcmp(raw+71822,next+71822,old_pos-71822));
    CHECK(next[old_pos]==255 && next[old_pos+1]==216);
    CHECK(!memcmp(next+old_pos+2,jpg+graded.len-vlen+2,vlen-2));
    for (unsigned i=old_pos+vlen;i<new_rgb;i++) CHECK(!next[i]);
    CHECK(!memcmp(next+new_rgb,raw+old_rgb,1746360u));
    const unsigned old_raw=cr_lay_u32(raw+71818);
    CHECK(old_raw==old_rgb+1746360u && total-new_raw==original.len-old_raw);
    CHECK(!memcmp(next+new_raw,raw+old_raw,original.len-old_raw));
    struct cr_layout layout;
    CHECK(cr_parse(next,71892,total,&layout));
    CHECK(layout.old_pos==old_pos && layout.old_len==vlen);
    CHECK(layout.raw_pos==new_raw && layout.raw_len==total-new_raw);
    CHECK(cr_lay_u32(next+4)==16 && old_pos-16+128<148*1024);
}

static void one(enum fault mode,unsigned cap,int expected,const char *label)
{
    fault=mode;limit=cap;
    allocated=renames=progress_time=0;
    inject=stopped=cancelled=lab_wait=cr_progress=0;
    card=(struct card_info){.free_space_raw=mode==SPACE?1:40960,.cluster_size=16384};
    files[RAW]=original; files[JPEG]=graded;
    swaps=in_resume=commit_now=ticks=0;
    int backup=mode==BACKUP_EXISTS || mode==RESTART_BACKUP;
    files[BACK]=(struct memfile){.data=backup?&sentinel:NULL};
    unsigned restart=mode>=FRESH_RESTART && mode<=RESTART_BACKUP;
    occupied=mode==TMP_EXISTS?1:mode==SKIP_MANY?32:mode==SKIP_ONE?2:mode==ALL_USED?33:
             mode==RESTART_SHORT || mode==RESTART_BACKUP?1:0;
    active=TMP+occupied;
    if (active==FILES) active=TMP;
    for (unsigned i=TMP;i<FILES;i++)
        files[i]=(struct memfile){.data=i<TMP+occupied?&sentinel:NULL};
    struct lab_request job={name[JPEG],7,restart};
    int result=cr_develop(&job,name[RAW],graded.len,hash^(mode==BAD_SUM));
    printf("%s: %d, %u renames, %u KiB\n",label,result,renames,allocated/1024);
    if (expected<0) CHECK(result==CR_CHANGED || result==CR_IO || result==CR_VERIFY);
    else CHECK(result==expected);
    if (mode==SUCCESS || expected==CR_SAVED) CHECK(allocated==cap && ticks);
    if (mode==RESUME) CHECK(swaps==63 && inject==6);
    for (unsigned i=TMP;i<TMP+occupied;i++)
        CHECK(files[i].data==&sentinel && !files[i].writing);
    if (expected!=CR_SPACE && expected!=CR_MEMORY && expected!=CR_SAVED &&
        expected!=CR_COLLISION && mode!=BAD_SUM) CHECK(inject);
    for (int i=0;i<FILES;i++) CHECK(!files[i].opened);
    if (mode>=PLAY_DELETE_RAW)
    {
        CHECK(inject==1 && !renames && !files[BACK].data && !files[active].data);
        for (unsigned i=RAW;i<=JPEG;i++)
            CHECK(files[i].data==camera_end[i].data && files[i].len==camera_end[i].len);
        return;
    }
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
        CHECK(files[BACK].data==(backup?&sentinel:NULL));
        CHECK(renames==(mode==FAIL_MOVE?1u:mode==FAIL_INSTALL?3u:0u));
    }
    for (unsigned i=TMP+occupied;i<FILES;i++)
        CHECK(files[i].data==((i==active && (result==CR_RECOVER || stopped))?candidate:NULL));
}

static void check_equal(void)
{
    uint32_t a[130]={0},b[130]={0};
    unsigned char *left=(unsigned char *)a,*right=(unsigned char *)b;
    for (unsigned len=0;len<=513;len++)
    {
        CHECK(cr_equal(left,right,len));
        for (unsigned at=0;at<len;at++)
        {
            left[at]^=0x80;
            CHECK(!cr_equal(left,right,len));
            left[at]^=0x80;
        }
    }
}

/* Move the end of metadata around the splice block and the sector edge,
 * leaving every byte of JPEG entropy and the expected CR2 unchanged. */
static void check_splice(unsigned skip)
{
    struct memfile source=graded;
    unsigned saved_hash=hash;
    unsigned char *extra=malloc(graded.len+65536u);
    CHECK(extra);
    static const int delta[]={-513,-512,-1,0,1};
    for (unsigned cap=8192;cap<=65536;cap*=2)
    {
        unsigned boundary=(skip+1024+cap-1)&~(cap-1);
        for (unsigned i=0;i<sizeof(delta)/sizeof(delta[0]);i++)
        {
            unsigned pad=boundary+delta[i]-skip;
            CHECK(pad>=4 && pad<65536);
            memcpy(extra,source.data,skip);
            memset(extra+skip,0,pad);
            extra[skip]=255;
            extra[skip+1]=0xe3;
            extra[skip+2]=(unsigned char)((pad-2)>>8);
            extra[skip+3]=(unsigned char)(pad-2);
            memcpy(extra+skip+pad,source.data+skip,source.len-skip);
            graded=(struct memfile){.data=extra,.len=source.len+pad};
            hash=lab_sum(2166136261u,graded.data,graded.len);
            one(SUCCESS,cap,CR_SAVED,"APP splice");
        }
    }
    free(extra);
    graded=source;
    hash=saved_hash;
}

int main(void)
{
    check_equal();
    original=load("private/camera/s15-new/DCIM/100CANON/IMG_3089.CR2");
    graded=load("private/camera/s15-new/DCIM/100CANON/IMG_3089.JPG");
    CHECK(original.len==29204333 && graded.len==9184672);
    unsigned skip=2;
    while (graded.data[skip]==255 && (graded.data[skip+1]&240)==224)
        skip+=2+256*graded.data[skip+2]+graded.data[skip+3];
    vlen=graded.len-skip+2;
    old_pos=cr_lay_u32(original.data+98);
    old_rgb=cr_lay_u32(original.data+71682);
    new_rgb=(old_pos+vlen+3u)&~3u;
    new_raw=new_rgb+1746360u;
    total=new_rgb+original.len-old_rgb;
    CHECK(old_pos==88704 && vlen==9162332 && new_rgb>old_rgb);
    candidate=malloc(original.len+graded.len+4); CHECK(candidate);
    replacement=malloc(original.len); CHECK(replacement && graded.len<original.len);
    hash=lab_sum(2166136261u,graded.data,graded.len);
    raw_hash=lab_sum(2166136261u,original.data,original.len);
    for (unsigned i=8192;i<=65536;i*=2) one(SUCCESS,i,CR_SAVED,"SUCCESS");
    check_splice(skip);
#define TEST(f,r) one(f,16384,r,#f)
    TEST(SPACE,CR_SPACE); TEST(NOMEM,CR_MEMORY);
    TEST(WRITE_SHORT,CR_IO); TEST(READ_SHORT,CR_IO); TEST(VERIFY_SHORT,CR_VERIFY);
    TEST(BAD_RAW,CR_VERIFY); TEST(BAD_JPEG,CR_VERIFY); TEST(BAD_SUM,CR_VERIFY);
    TEST(CANCEL_WRITE,CR_CHANGED); TEST(CANCEL_VERIFY,CR_CHANGED); TEST(CANCEL_COMMIT,CR_CHANGED);
    TEST(CHANGED_HEAD,CR_CHANGED); TEST(BACKUP_EXISTS,CR_COLLISION); TEST(TMP_EXISTS,CR_COLLISION);
    TEST(FAIL_MOVE,CR_MOVE); TEST(FAIL_INSTALL,CR_RESTORED);
    TEST(FAIL_RESTORE,CR_RECOVER); TEST(POWER_GAP,CR_RECOVER);
    TEST(BAD_RGB,CR_VERIFY); TEST(BAD_HEADER,CR_VERIFY); TEST(BAD_RAW_LAST,CR_VERIFY);
    TEST(FRESH_RESTART,CR_SAVED); TEST(SKIP_ONE,CR_SAVED); TEST(SKIP_MANY,CR_SAVED);
    TEST(ALL_USED,CR_COLLISION); TEST(RESTART_SHORT,CR_IO); TEST(RESTART_BACKUP,CR_COLLISION);
    TEST(RESUME,CR_SAVED); TEST(RESUME_CHANGED,CR_CHANGED); TEST(SEEK_FAIL,CR_IO);
    TEST(STOP_DURING_READ,-1); TEST(STOP_DURING_VERIFY_READ,-1); TEST(STOP_BEFORE_VERIFY,-1);
    /* Three interrupted ranges in each of the write and verification
     * passes, plus a final pause immediately before the commit gate. */
    for (play_stage=0;play_stage<=6;play_stage++)
    {
        printf("Native review mutation at stage %u\n",play_stage);
        TEST(PLAY_DELETE_RAW,-1); TEST(PLAY_DELETE_JPEG,-1); TEST(PLAY_DELETE_BOTH,-1);
        TEST(PLAY_REPLACE_RAW,-1); TEST(PLAY_REPLACE_JPEG,-1);
    }
    CHECK(hash==lab_sum(2166136261u,graded.data,graded.len));
    CHECK(raw_hash==lab_sum(2166136261u,original.data,original.len));
    free(graded.data); free(original.data); free(candidate); free(replacement);
    puts("PASS in-memory 3089 preview, four buffer sizes, 20 JPEG splice cases, 30 fault/restart paths, 3 power edges, 35 playback edits");
    return 0;
}
