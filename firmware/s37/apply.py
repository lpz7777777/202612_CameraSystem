"""Layer S37 after the checked IO patch on an S36.1 tree."""
from pathlib import Path
assert __debug__
def edit(name,before,after,n=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(before)==n,(name,before)
    p.write_text(s.replace(before,after))
edit('studio_link.inc','\\"build\\":\\"S36.1\\"','\\"build\\":\\"S37\\"',2)
s='s35_storage.h'
edit(s,'union s35_storage {','''struct s37_mcu {
    unsigned magic,seq,serial,file,mask,fail,size[2],reserved[8];
    unsigned words[24][64];
};
_Static_assert(sizeof(struct s37_mcu)==6208,"wire length");
union s35_storage {''')
edit(s,'    } report;','''        struct s37_mcu blocks;
        char path37[2][40]; /* private, never part of the wire report */
    } report;''')
edit(s,'bytes[1792]','bytes[3392]')
edit(s,'==7168','==13568')
anchor='static volatile unsigned h33_armed;'
edit('h33.inc',anchor,anchor+'''
#define b37 (st35.blocks)
#define S37_ITEM 0x81200537u
#define S37_JPG  0x81200538u
#define S37_CR2  0x81200539u
/* The publisher passes its verified local name. No host path or index. */
static void __attribute__((target("thumb"),noinline,unused)) s37_bind(unsigned k,const char *p,unsigned size)
{
    if (!studio_tables || !h33_armed || h33_armed!=b37.seq || !h33.file ||
        h33.serial!=lab_job_done || lab_job_serial!=lab_job_done || k>1 ||
        size<8192u || size>67108864u || strlen(p)!=36 ||
        memcmp(p,"ML/FILM/BACKUP/",15) || p[23]!='/' ||
        memcmp(p+32,k?".CR2":".JPG",4)) return;
    unsigned file=0;
    for (unsigned i=15;i<32;i++) {
        unsigned v=(unsigned char)p[i];
        if (i==23) continue;
        if (v>='0' && v<='9') {
            if (i>=28) file=file*10+v-'0';
        } else if (i>=28 || (v!='_' && (v<'A' || v>'Z'))) return;
    }
    if (file!=h33.file) return;
    memcpy(st35.path37[k],p,37);
    b37.size[k]=size;
}''')
edit('lab.inc','    if (lab_sized(j->path,bytes) && !lab_exists(tmp)) return 3;','''    if (lab_sized(j->path,bytes) && !lab_exists(tmp)) {
#ifdef S37_ITEM
        s37_bind(0,backup,size);
#endif
        return 3;
    }''')
line='    studio_rt_trace(ST_EV_CARD,result,c.cap);'
edit('cr2_preview.inc',line,'''#ifdef S37_ITEM
    if (result==CR_SAVED) s37_bind(1,c.backup,c.bytes);
#endif
'''+line)
w='d5_watch.inc'
line='    memset(&trace36,0,sizeof(trace36));'
edit(w,line,line+'''
    memset(&b37,0,sizeof(b37));memset(st35.path37,0,sizeof(st35.path37));
    b37.seq=seq;''')
line='static void __attribute__((target("thumb"),noinline)) s35_grid'
edit(w,line,'''/* One 16x8 MCU per accepted row, inside the checked s35_ram interval.
 * W18's input to R25 is already a reduced frame. Preserve packed bytes.
 * At most 128 volatile word reads, no allocation or calls to file services. */
static inline void __attribute__((target("thumb"),always_inline)) s37_block(unsigned slot,unsigned row,unsigned a,unsigned route,unsigned rd)
{
    unsigned dec=slot==2, k=slot*8+row, bit=1u<<k;
    if (!b37.seq || b37.seq!=d5.seq || (b37.mask&bit)) return;
    unsigned pitch=dec?3888:10368;
    unsigned pos=a+(dec?40+160*row:104+216*row)*pitch+(dec?112+240*row:320+640*row)*2;
    unsigned *out=b37.words[k];
    unsigned mismatch=0;
    for (unsigned y=0;y<8;y++,pos+=pitch) {
        for (unsigned x=0;x<8;x++) {
#ifndef SL_HOST_TEST
            const volatile unsigned *p=(const volatile unsigned *)(uintptr_t)(pos+x*4);
            unsigned v=*p;
            mismatch|=v^*p;
#else
            unsigned v=mock_block37(pos+x*4);
            mismatch|=v^mock_block37(pos+x*4);
#endif
            out[y*8+x]=v;
        }
    }
    if (mismatch || (!dec && trace36.change && s36_changed()) || !d5_clock() ||
        d5_state(dec?25:28,dec?18:22)!=3 || !d5_clock() ||
        d5_route(dec?18:22)!=route || (shamem_read(rd+8)|0x40000000u)!=a) {
        for (unsigned i=0;i<64;i++) out[i]=0;
        b37.fail|=bit;
    } else b37.mask|=bit;
}
'''+line)
edit(w,'    p35.mask[slot]|=1u<<row;','''    p35.mask[slot]|=1u<<row;
    s37_block(slot,row,a,route,rd);''')
line='static int __attribute__((target("thumb"))) s35_read'
edit(w,line,'''static int __attribute__((target("thumb"),noinline)) s37_ready(unsigned seq,unsigned token)
{
    return studio_tables && !d5_active && d5.reason==1 && h34_enabled() &&
        seq && seq==h33_armed && seq==b37.seq && seq==d5.seq &&
        token==sl_epoch && token==d5_epoch && h33.file && (h33.mask&256u) &&
        lab_job_serial==lab_job_done && h33.serial==lab_job_done &&
        get_shooting_card() && h33.file==(unsigned)get_shooting_card()->file_number &&
        (unsigned)(get_ms_clock()-lab_done_ms)<300000u;
}
static int __attribute__((target("thumb"),noinline)) s37_read(void *buf,unsigned off,unsigned n,unsigned seq,unsigned token,unsigned id)
{
    if (!s37_ready(seq,token)) return 0;
    if (id==S37_ITEM) {
        if (off || n!=sizeof(b37)) return 0;
        struct s37_mcu *v=buf;
        memcpy(v,&b37,n);
        v->magic=0x37334d53;v->serial=h33.serial;v->file=h33.file;
    } else {
        unsigned k=id-S37_JPG;
        if (k>1 || !b37.size[0] || !b37.size[1] || off%SL_PACKET || !n || n>SL_PACKET) return 0;
        unsigned bytes=b37.size[k];
        if (off>=bytes || n!=MIN(SL_PACKET,bytes-off)) return 0;
        const char *path=st35.path37[k];
        if (!lab_sized(path,bytes)) return 0;
        FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
        if (!f) return 0;
        int ok=(!off || FIO_SeekSkipFile(f,off,SEEK_SET)==off) && FIO_ReadFile(f,buf,n)==(int)n;
        FIO_CloseFile(f);
        if (!ok) return 0;
    }
    return s37_ready(seq,token);
}
'''+line)
edit('rs_console.inc','off>=345600 || n>345600-off','((id!=S37_JPG && id!=S37_CR2) && (off>=345600 || n>345600-off))')
edit('rs_console.inc','int ok=id==S36_ITEM ?', '''int ok=(id>=S37_ITEM && id<=S37_CR2) ? s37_read(buf,off,n,rs_seq,token,id) :
           id==S36_ITEM ?''')
