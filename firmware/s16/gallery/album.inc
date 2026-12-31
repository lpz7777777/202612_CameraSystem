/* SPDX-License-Identifier: GPL-2.0-or-later
 * The physical PLAY still reaches Canon once. The GUI task changes just
 * the request; only film_play opens files, indexes the card or paints. */
enum { PV_LIMIT=512 };
struct pv_ref { unsigned key,size; char dir[9],name[13]; };
struct pv_catalog { struct pv_ref files[PV_LIMIT]; uint16_t order[PV_LIMIT]; };
static struct pv_catalog *pv_book;
static volatile int pv_zoom,pv_dx,pv_dy,pv_info,pv_dir;
static volatile unsigned pv_ticket,pv_loaded,pv_detail,pv_tiles,pv_uses;
static unsigned pv_request,pv_background;

static int pv_reading(void)
{
    return pv_ticket==pv_request && !pview_leave && pview_allowed() &&
           studio_rt_can(pv_background?ST_RT_PRELOAD:ST_RT_VIEW);
}
static void *pv_mem(unsigned n,unsigned extra)
{
    return studio_rt_alloc(pv_background?ST_RT_PRELOAD:ST_RT_VIEW,n,MEM_LAB|extra);
}
static unsigned pv_digits(const char *s,unsigned n)
{
    unsigned v=0;
    for (unsigned i=0;i<n;i++)
    {
        if (s[i]<'0' || s[i]>'9') return 0;
        v=v*10+s[i]-'0';
    }
    return v;
}
static int pv_dcf(const char *s,unsigned n)
{
    if (strlen(s)!=n) return 0;
    for (int i=0;i<8;i++)
        if (s[i]!='_' && !(s[i]>='A' && s[i]<='Z') && !(s[i]>='0' && s[i]<='9')) return 0;
    return 1;
}
static void pv_add(int *entries,const char *folder,const struct fio_file *f,unsigned prefix)
{
    if ((f->mode&ATTR_DIRECTORY) || f->size<128 || f->size>40u*1024*1024 ||
        !pv_dcf(f->name,12) || strcmp(f->name+8,".JPG")) return;
    unsigned number=pv_digits(f->name+4,4);
    if (!number) return;
    unsigned k=prefix+number;
    int low=0,high=*entries;
    while (low<high)
    {
        int m=(low+high)/2;
        if (pv_book->files[pv_book->order[m]].key>=k) low=m+1;
        else high=m;
    }
    if (low==PV_LIMIT) return;
    int index=*entries==PV_LIMIT ? pv_book->order[PV_LIMIT-1] : (*entries)++;
    for (int j=*entries-1;j>low;j--) pv_book->order[j]=pv_book->order[j-1];
    pv_book->order[low]=index;
    struct pv_ref *ref=&pv_book->files[index];
    ref->key=k;ref->size=f->size;
    memcpy(ref->dir,folder,9);
    memcpy(ref->name,f->name,13);
}
static int pv_index(void)
{
    pv_book=pv_mem(sizeof(*pv_book),0);
    if (!pv_book) return 0;
    struct fio_file dir,file;
    struct fio_dirent *root=FIO_FindFirstEx("B:/DCIM",&dir);
    if (!root || IS_ERROR(root)) return 0;
    int n=0;
    unsigned seen=0;
    do
    {
        if (!pv_reading()) break;
        if (!(dir.mode&ATTR_DIRECTORY) || !pv_dcf(dir.name,8)) continue;
        unsigned folder=pv_digits(dir.name,3);
        if (folder<100) continue;
        char path[32];
        snprintf(path,sizeof(path),"B:/DCIM/%s",dir.name);
        struct fio_dirent *sub=FIO_FindFirstEx(path,&file);
        if (!sub || IS_ERROR(sub)) continue;
        do
        {
            if (!pv_reading()) break;
            pv_add(&n,dir.name,&file,folder*10000);
            if ((++seen&127)==0) msleep(10);
        } while (FIO_FindNextEx(sub,&file)==0);
        FIO_FindClose(sub);
    } while (FIO_FindNextEx(root,&dir)==0);
    FIO_FindClose(root);
    return n;
}

/* Only a verified cache record may identify a historical file as a
 * rendered stock. The pathname always comes from the live directory. */
static void pv_historical(struct pview_item *it,unsigned num)
{
    char path[40];
    unsigned slot=(num-1)%PVIEW_MAX;
    pv_name(path,slot);
    if (!lab_sized(path,PV_LENGTH)) return;
    unsigned char *b=pv_mem(512,MEM_DMA);
    if (!b) return;
    FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    if (f && FIO_ReadFile(f,b,512)==512 && !memcmp(b,pv_magic,16) &&
        b[16]==slot && b[17]==14 && b[18]>0 && b[18]<COUNT(studio_film_stock) &&
        !memcmp(b+32,it->path,30))
    {
        unsigned record[6];
        memcpy(record,b+64,24);
        if (record[0]==0x36315650 && record[1]==it->bytes && record[2] &&
            lab_sum(2166136261u,b,84)==record[5])
        {
            it->head=record[2];it->checksum=record[3];it->preview=record[4];
            it->slot=slot;it->id=b[18];
        }
    }
    if (f) FIO_CloseFile(f);
    studio_rt_free(b);
}
static struct pview_item pv_item(int pos,unsigned total,int metadata)
{
    if (!pv_book) return pview_saved[(total-1-pos)%PVIEW_MAX];
    struct pv_ref *ref=&pv_book->files[pv_book->order[pos]];
    struct pview_item item={.bytes=ref->size};
    snprintf(item.path,sizeof(item.path),"B:/DCIM/%s/%s",ref->dir,ref->name);
    for (unsigned i=0;i<MIN(total,PVIEW_MAX);i++)
    {
        struct pview_item *known=&pview_saved[(total-1-i)%PVIEW_MAX];
        if (known->bytes==item.bytes && !strcmp(known->path,item.path)) return *known;
    }
    if (metadata) pv_historical(&item,ref->key%10000);
    return item;
}

int studio_lab_play_event(struct event *event)
{
    int key=event->param;
    if (!lab_viewing)
    {
        if (key!=BGMT_PLAY || IS_FAKE(event) || !pview_allowed() ||
            lab_running || lab_busy() || lab_shooting || lab_head!=lab_tail ||
            get_shooting_card()!=get_ml_card() ||
            (lab_full_at && (unsigned)(get_ms_clock()-lab_full_at)<3000) ||
            (lab_job_done && (unsigned)(get_ms_clock()-lab_done_ms)<200 && studio_lab_state!=3) ||
            !studio_shoot_dialog() || studio_film_busy || studio_menu_returning) return 1;
        pview_leave=pview_pos=pview_count=0;
        pv_zoom=pv_dx=pv_dy=pv_info=0;
        pv_dir=1;
        pv_ticket=pv_request=pv_background=0;
        pv_started=get_ms_clock();
        pv_owned=pv_idle=pv_presented=pv_repeat=0;
        pv_loaded=pv_detail=pv_tiles=pv_uses=0;
        lab_viewing=1;
        lab_signal(LAB_VIEW);
        return 1;
    }
    if (key==BGMT_PRESS_HALFSHUTTER && !IS_FAKE(event))
    {
        pview_leave=1;
        lab_signal(LAB_VIEW);
        return 1;
    }
    if (key==BGMT_TOUCH_1_FINGER || key==BGMT_UNTOUCH_1_FINGER ||
        key==BGMT_TOUCH_2_FINGER || key==BGMT_UNTOUCH_2_FINGER) return 0;
    if (key<0 || key>BGMT_UNPRESS_DOWN) return 1;
    if (pview_leave || IS_FAKE(event)) return 0;
    if (key==BGMT_MENU) pview_leave=1;
    else if (key==BGMT_PLAY)
    {
        if (!pv_presented || (unsigned)(get_ms_clock()-pv_started)<250)
        { ++pv_repeat;return 0; }
        pview_leave=2;
    }
    else if (pview_count)
    {
        int z=pv_zoom;
        int step=(key==BGMT_WHEEL_UP || key==BGMT_WHEEL_LEFT)?1:
                 (key==BGMT_WHEEL_DOWN || key==BGMT_WHEEL_RIGHT)?-1:0;
        int x=(key==BGMT_PRESS_RIGHT)-(key==BGMT_PRESS_LEFT);
        int y=(key==BGMT_PRESS_DOWN)-(key==BGMT_PRESS_UP);
        if (key==BGMT_INFO) pv_info=(pv_info+1)%3;
        else if (key==BGMT_Q) z=z<0?0:-1;
        else if (key==BGMT_PRESS_SET) {if (z) z=0;else pv_info=(pv_info+1)%3;}
        else if (key==BGMT_PRESS_ZOOM_IN) z=MIN(z+1,3);
        else if (key==BGMT_PRESS_ZOOM_OUT) z=MAX(-1,z-1);
        else if (z>0 && (x||y||step))
        {
            if (step) z=MAX(0,MIN(3,z+step));
            else
            {
                pv_dx+=x*(1296>>z);
                pv_dy+=y*(864>>z);
            }
        }
        else if (x || y || step)
        {
            int d=step ? step : z<0 ? x+3*y : -x+9*y;
            pv_dir=d<0?-1:1;
            pview_pos=(pview_pos+d%pview_count+pview_count)%pview_count;
        }
        else return 0;
        if (z<=0) pv_dx=pv_dy=0;
        else
        {
            int mx=2592-(2592>>z),my=1728-(1728>>z);
            pv_dx=MAX(-mx,MIN(mx,pv_dx));
            pv_dy=MAX(-my,MIN(my,pv_dy));
        }
        pv_zoom=z;
        ++pv_ticket;
    }
    lab_signal(LAB_VIEW);
    return 0;
}
