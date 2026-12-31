/* SPDX-License-Identifier: GPL-2.0-or-later
 * Signed UYVY, full width 4:2:2 iMCU strip. Host analysis only. No RGB conversion.
 * No exported image data. All comparisons use the same local IJG ISLOW build.
 */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include "jpeglib.h"

enum { W=5184, H=8, N=W*H, CAP=524288, SAMPLES=2*N };
typedef unsigned char byte;
typedef struct {
    byte y[N],u[N/2],v[N/2];
} Planes;
typedef struct {
    byte *data;
    unsigned long len;
} Blob;
typedef struct {
    Planes p;
    unsigned qt[2][64];
    JHUFF_TBL ht[4];
    int16_t coef[SAMPLES];
    unsigned long len,scan;
} Picture;
typedef struct {
    unsigned n,nonzero,max;
    uint64_t abs_sum,ssq;
} Metric;
static Planes input;
static Picture received,q95,same,ones;
static unsigned unity[2][64];

static void load_uyvy(const char *path) {
    byte row[2*W];
    FILE *f=fopen(path,"rb");assert(f);
    for(int j=0;j<H;j++){
        assert(fread(row,1,sizeof(row),f)==sizeof(row));
        for(int i=0;i<W;i+=2) {
            int k=j*W+i;
            input.y[k]=row[2*i+1];input.y[k+1]=row[2*i+3];
            input.u[k/2]=row[2*i]^128;input.v[k/2]=row[2*i+2]^128;
        }
    }
    assert(fgetc(f)==EOF && !ferror(f));fclose(f);
}
static void lines(JSAMPROW a[3][8],Planes *p) {
    for(int j=0;j<8;j++){
        a[0][j]=p->y+j*W;a[1][j]=p->u+j*W/2;a[2][j]=p->v+j*W/2;
    }
}
static Blob encode(unsigned table[2][64]) {
    struct jpeg_compress_struct c={0};
    struct jpeg_error_mgr err;
    Blob b={0};
    c.err=jpeg_std_error(&err);jpeg_create_compress(&c);
    jpeg_mem_dest(&c,&b.data,&b.len);
    c.image_width=W;c.image_height=H;c.input_components=3;c.in_color_space=JCS_YCbCr;
    jpeg_set_defaults(&c);jpeg_set_quality(&c,95,TRUE);
    if(table) for(int k=0;k<2;k++)jpeg_add_quant_table(&c,k,table[k],100,TRUE);
    c.write_JFIF_header=FALSE;c.write_Adobe_marker=FALSE;c.dct_method=JDCT_ISLOW;
    c.raw_data_in=TRUE;c.comp_info[0].v_samp_factor=1;
    assert(c.comp_info[0].h_samp_factor==2 && !c.optimize_coding);
    jpeg_start_compress(&c,TRUE);
    JSAMPROW a[3][8];JSAMPARRAY p[3]={a[0],a[1],a[2]};
    lines(a,&input);
    assert(jpeg_write_raw_data(&c,p,8)==8);
    jpeg_finish_compress(&c);assert(!err.num_warnings);jpeg_destroy_compress(&c);
    return b;
}
static unsigned scan_bytes(Blob b) {
    byte *p=b.data;
    assert(b.len>591 && b.len<CAP && p[0]==255 && p[1]==216 &&
           p[b.len-2]==255 && p[b.len-1]==217);
    unsigned pos=2,frames=0;
    for(;;){
        assert(pos+4<b.len && p[pos]==255);
        unsigned code=p[pos+1],n=p[pos+2]*256+p[pos+3];
        assert(n>=2 && pos+n+2<b.len-2);
        if(code==192)frames++;
        pos+=n+2;
        if(code==218)break;
    }
    assert(frames==1);
    for(unsigned i=pos;i<b.len-2;i++)if(p[i]==255){assert(i+1<b.len-2 && p[i+1]==0);i++;}
    return b.len-pos-2;
}
static void open_blob(struct jpeg_decompress_struct *d,struct jpeg_error_mgr *err,Blob b) {
    d->err=jpeg_std_error(err);jpeg_create_decompress(d);jpeg_mem_src(d,b.data,b.len);
    assert(jpeg_read_header(d,TRUE)==JPEG_HEADER_OK);
    assert(d->image_width==W && d->image_height==H && !d->progressive_mode &&
           !d->arith_code && !d->restart_interval && d->num_components==3 &&
           d->comps_in_scan==3 && d->data_precision==8);
    for(int i=0;i<3;i++) {
        jpeg_component_info *c=d->comp_info+i;
        assert(c->component_id==1+i && c->quant_tbl_no==!!i && c->dc_tbl_no==!!i &&
               c->ac_tbl_no==!!i && c->h_samp_factor==(i?1:2) && c->v_samp_factor==1);
    }
}
static void parse(Blob b,Picture *pic) {
    struct jpeg_decompress_struct d={0};struct jpeg_error_mgr err;
    pic->len=b.len;pic->scan=scan_bytes(b);
    open_blob(&d,&err,b);
    for(int k=0;k<2;k++){
        assert(d.quant_tbl_ptrs[k] && d.dc_huff_tbl_ptrs[k] && d.ac_huff_tbl_ptrs[k]);
        for(int i=0;i<64;i++){
            pic->qt[k][i]=d.quant_tbl_ptrs[k]->quantval[i];
            assert(pic->qt[k][i]>0 && pic->qt[k][i]<=255);
        }
        pic->ht[k]=*d.dc_huff_tbl_ptrs[k];pic->ht[k+2]=*d.ac_huff_tbl_ptrs[k];
    }
    d.raw_data_out=TRUE;d.do_fancy_upsampling=FALSE;d.dct_method=JDCT_ISLOW;
    assert(jpeg_start_decompress(&d));
    JSAMPROW a[3][8];JSAMPARRAY p[3]={a[0],a[1],a[2]};
    lines(a,&pic->p);
    assert(jpeg_read_raw_data(&d,p,8)==8 && jpeg_finish_decompress(&d));
    assert(!err.num_warnings);jpeg_destroy_decompress(&d);
    open_blob(&d,&err,b);
    jvirt_barray_ptr *blocks=jpeg_read_coefficients(&d);
    assert(blocks);
    int n=0;
    for(int k=0;k<3;k++){
        jpeg_component_info *c=d.comp_info+k;
        assert(c->height_in_blocks==1 && c->width_in_blocks==(k?W/16:W/8));
        JBLOCKROW row=(*d.mem->access_virt_barray)((j_common_ptr)&d,blocks[k],0,1,FALSE)[0];
        for(unsigned u=0;u<c->width_in_blocks;u++)for(int j=0;j<64;j++)pic->coef[n++]=row[u][j];
    }
    assert(n==SAMPLES && jpeg_finish_decompress(&d) && !err.num_warnings);
    jpeg_destroy_decompress(&d);
    free(b.data);
}
static int same_dht(const Picture *a,const Picture *b) {
    for(int k=0;k<4;k++){
        unsigned count=0;
        for(int i=1;i<=16;i++)count+=a->ht[k].bits[i];
        assert(count && count<=256);
        if(memcmp(a->ht[k].bits+1,b->ht[k].bits+1,16) ||
           memcmp(a->ht[k].huffval,b->ht[k].huffval,count))return 0;
    }
    return 1;
}
static void add(Metric *m,int d){
    unsigned v=(unsigned)abs(d);
    m->n++;m->nonzero+=(v!=0);
    if(v>m->max)m->max=v;
    m->abs_sum+=v;m->ssq+=(uint64_t)v*v;
}
static void metric(const char *name,Metric m){
    printf("\"%s\":{\"n\":%u,\"different\":%u,\"max\":%u,\"mae\":%.8f,\"mse\":%.9f}",
           name,m.n,m.nonzero,m.max,(double)m.abs_sum/m.n,(double)m.ssq/m.n);
}
static void pixels(const char *name,const Planes *a,const Planes *b){
    Metric all={0},y={0},u={0},v={0};
    for(int i=0;i<N;i++)add(&y,(int)a->y[i]-b->y[i]);
    for(int i=0;i<N/2;i++){add(&u,(int)a->u[i]-b->u[i]);add(&v,(int)a->v[i]-b->v[i]);}
    for(int i=0;i<SAMPLES;i++)add(&all,(int)((byte *)a)[i]-((byte *)b)[i]);
    printf("\"%s\":{",name);metric("all",all);putchar(',');metric("y",y);putchar(',');
    metric("cb",u);putchar(',');metric("cr",v);printf("},");
}
static void compare_coefficients(void) {
    Metric native[2]={{0}},phys[2]={{0}},rounding[2]={{0}};
    for(int i=0;i<SAMPLES;i++){
        int k=i>=N,j=i%64,ac=!!j;
        int a=received.coef[i],x=a*(int)received.qt[k][j],q=(int)q95.qt[k][j];
        int v=(abs(x)+(q>>1))/q;
        if(x<0)v=-v;
        add(&native[ac],a-(int)same.coef[i]);
        add(&phys[ac],x-q*(int)q95.coef[i]);
        add(&rounding[ac],v-(int)q95.coef[i]);
    }
    metric("dc_vs_ijg_same_dqt",native[0]);putchar(',');metric("ac_vs_ijg_same_dqt",native[1]);putchar(',');
    metric("dc_dequant_vs_q95",phys[0]);putchar(',');metric("ac_dequant_vs_q95",phys[1]);putchar(',');
    metric("dc_requant_vs_q95",rounding[0]);putchar(',');metric("ac_requant_vs_q95",rounding[1]);putchar(',');
}
int main(int argc,char **argv){
    assert(argc==3 && sizeof(Planes)==SAMPLES);
    load_uyvy(argv[1]);
    FILE *f=fopen(argv[2],"rb");assert(f);
    Blob b={malloc(CAP),0};assert(b.data);
    b.len=fread(b.data,1,CAP,f);
    assert(b.len<CAP && feof(f) && !ferror(f));fclose(f);
    parse(b,&received);
    parse(encode(NULL),&q95);
    parse(encode(received.qt),&same);
    for(int k=0;k<2;k++)for(int i=0;i<64;i++)unity[k][i]=1;
    parse(encode(unity),&ones);
    printf("{\"bytes\":%lu,\"scan\":%lu,\"q95_scan\":%lu,\"same_dqt_scan\":%lu,\"all_one_scan\":%lu,",
           received.len,received.scan,q95.scan,same.scan,ones.scan);
    printf("\"dht_ijg\":%d,\"dqt_q95\":%d,\"dqt_ones\":%d,",
           same_dht(&received,&q95),!memcmp(received.qt,q95.qt,sizeof(q95.qt)),!memcmp(received.qt,unity,sizeof(unity)));
    pixels("hw_vs_input",&received.p,&input);
    pixels("hw_vs_ijg_same_dqt",&received.p,&same.p);
    pixels("q95_vs_input",&q95.p,&input);
    pixels("hw_vs_q95",&received.p,&q95.p);
    compare_coefficients();
    printf("\"dqt_natural\":[");
    for(int k=0;k<2;k++){
        if(k)putchar(',');
        putchar('[');
        for(int j=0;j<64;j++)printf("%s%u",j?",":"",received.qt[k][j]);
        putchar(']');
    }
    puts("]}");
    return 0;
}
