/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only comparison. A candidate is never saved. Validate every output sample,
 * marker and block in local memory. Input: original 5184x3456 graded signed UYVY.
 */
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
#include "jpeglib.h"
#include "requant.c"

enum { W=5184,H=3456,SIZE=2*W*H, LIMIT=40*1024*1024 };
typedef unsigned char u8;
struct blob {u8 *p; unsigned long n;};
static u8 src[SIZE],dest[LIMIT],reference[SIZE],work[SIZE];
static unsigned count;
static unsigned one[64];

static int append(void *ctx,const u8 *p,unsigned n){
    (void)ctx;
    if(n>sizeof(dest)-count)return 0;
    memcpy(dest+count,p,n);count+=n;
    return 1;
}

static struct blob compress_band(int x,int y,int width,int height,int unity,unsigned restart){
    struct jpeg_compress_struct c={0};struct jpeg_error_mgr err;
    struct blob out={0};
    c.err=jpeg_std_error(&err);jpeg_create_compress(&c);jpeg_mem_dest(&c,&out.p,&out.n);
    c.image_width=width;c.image_height=height;c.input_components=3;c.in_color_space=JCS_YCbCr;
    jpeg_set_defaults(&c);jpeg_set_quality(&c,95,TRUE);
    if(unity)for(int i=0;i<2;i++)jpeg_add_quant_table(&c,i,one,100,TRUE);
    c.write_JFIF_header=FALSE;c.write_Adobe_marker=FALSE;c.dct_method=JDCT_ISLOW;
    c.raw_data_in=TRUE;c.comp_info[0].v_samp_factor=1;c.restart_interval=restart;
    jpeg_start_compress(&c,TRUE);
    JSAMPROW a[3][8];JSAMPARRAY p[3]={a[0],a[1],a[2]};
    for(int row=y;row<y+height;row+=8){
        for(int k=0;k<8;k++){
            unsigned at=(row+k)*W+x;
            a[0][k]=src+at;a[1][k]=src+W*H+at/2;a[2][k]=a[1][k]+W*H/2;
        }
        assert(jpeg_write_raw_data(&c,p,8)==8);
    }
    jpeg_finish_compress(&c);assert(!err.num_warnings);
    jpeg_destroy_compress(&c);
    return out;
}

static void open_image(struct jpeg_decompress_struct *d,struct jpeg_error_mgr *e,const struct blob b){
    d->err=jpeg_std_error(e);jpeg_create_decompress(d);jpeg_mem_src(d,b.p,b.n);
    assert(jpeg_read_header(d,TRUE)==JPEG_HEADER_OK && d->image_width==W && d->image_height==H);
}
static void read_plane(struct blob b,u8 *output) {
    struct jpeg_decompress_struct d={0};struct jpeg_error_mgr err;
    open_image(&d,&err,b);
    d.dct_method=JDCT_ISLOW;d.raw_data_out=TRUE;d.do_fancy_upsampling=FALSE;
    assert(jpeg_start_decompress(&d));
    JSAMPROW a[3][8];JSAMPARRAY p[3]={a[0],a[1],a[2]};
    for(int row=0;row<H;row+=8) {
        for(int i=0;i<8;i++){
            a[0][i]=output+(row+i)*W;a[1][i]=output+W*H+(row+i)*W/2;a[2][i]=a[1][i]+W*H/2;
        }
        assert(jpeg_read_raw_data(&d,p,8)==8);
    }
    assert(jpeg_finish_decompress(&d) && !err.num_warnings);
    jpeg_destroy_decompress(&d);
}

static void oracle(struct blob fine,struct blob converted,struct blob q95) {
    struct jpeg_decompress_struct d[3]={{0}};struct jpeg_error_mgr e[3];
    open_image(d,e,fine);open_image(d+1,e+1,converted);open_image(d+2,e+2,q95);
    jvirt_barray_ptr *coef[3];for(int i=0;i<3;i++)coef[i]=jpeg_read_coefficients(d+i);
    uint64_t checked=0,diff=0,ties=0,blocks_tied=0,diff_not_tied=0;
    for(unsigned i=0;i<3;i++){
        for(unsigned y=0;y<d->comp_info[i].height_in_blocks;y++){
            JBLOCKROW r[3];
            for(int j=0;j<3;j++)
                r[j]=(*d[j].mem->access_virt_barray)((j_common_ptr)&d[j],coef[j][i],y,1,FALSE)[0];
            for(unsigned x=0;x<d->comp_info[i].width_in_blocks;x++){
                int uncertain=0;
                for(int k=0;k<64;k++){
                    int q=d[2].quant_tbl_ptrs[!!i]->quantval[k];
                    assert(d[1].quant_tbl_ptrs[!!i]->quantval[k]==q && d->quant_tbl_ptrs[!!i]->quantval[k]==1);
                    int a=r[0][x][k],b=r[1][x][k],c=r[2][x][k];
                    int val=(abs(a)+q/2)/q;
                    assert((a<0?-val:val)==b);
                    int ambig=(2*(abs(a)%q)==q);
                    if(ambig)uncertain=1;
                    ties+=ambig;
                    diff+=b!=c;
                    diff_not_tied+=(b!=c && !ambig);
                    assert(abs(b-c)<=1);
                    checked++;
                }
                blocks_tied+=uncertain;
            }
        }
    }
    for(int i=0;i<3;i++){
        assert(jpeg_finish_decompress(d+i) && !e[i].num_warnings);jpeg_destroy_decompress(d+i);
    }
    assert(checked==SIZE && !diff_not_tied);
    printf("\"coef_total\":%lu,\"coef_diff\":%lu,\"ties\":%lu,\"blocks_tied\":%lu,",
           (unsigned long)checked,(unsigned long)diff,(unsigned long)ties,(unsigned long)blocks_tied);
}

static void test_bad(const u8 *scan,unsigned n){
    struct bands39 s;
    count=0;
    assert(begin39(&s,5184,append,NULL));
    assert(!piece39(&s,1,scan,n,1) && !piece39(&s,0,scan,n,1) && !end39(&s));
    count=0;
    assert(begin39(&s,5184,append,NULL));
    assert(!piece39(&s,0,scan,n-1,1) && !end39(&s));
    count=0;
    assert(begin39(&s,5184,append,NULL));
    assert(!piece39(&s,0,scan,524289,1) && !end39(&s));
    count=0;
    assert(begin39(&s,5184,append,NULL));
    assert(!piece39(&s,0,(const u8 *)"\xff\xd9",2,1) && !end39(&s));
}

static void compare(int width,int unity,struct blob q95,struct blob lossless) {
    struct bands39 s;
    unsigned ntiles=0,peak=0,sum=0;
    /* Independent oracle for DRI/RST. Compare scan bodies, including fill. */
    struct blob restarted=compress_band(0,0,W,H,unity,(unsigned)width/16);
    unsigned long ri=2+sizeof(header)+6;
    unsigned cap=width==1728?196608:524288;
    count=0;
    assert(append(NULL,(const u8 *)"\xff\xd8",2));
    assert(begin39(&s,width,append,NULL));
    for(unsigned y=0;y<H;y+=8)for(unsigned x=0;x<W;x+=width){
        struct blob tile=compress_band(x,y,width,8,unity,0);
        assert(tile.n>sizeof(header)+4 && tile.n<=cap);
        assert(tile.p[0]==255 && tile.p[1]==216 && tile.p[tile.n-2]==255 && tile.p[tile.n-1]==217);
        for(unsigned j=0;j<sizeof(header);j++){
            unsigned b=header[j];
            if(j==AT_HEIGHT)b=0;
            if(j==AT_HEIGHT+1)b=8;
            if(j==AT_HEIGHT+2)b=(unsigned)width>>8;
            if(j==AT_HEIGHT+3)b=width&255;
            if(unity && ((j>=5 && j<69) || (j>=74 && j<138)))b=1;
            assert(tile.p[j+2]==b);
        }
        unsigned n=tile.n-sizeof(header)-4;
        const u8 *scan=tile.p+2+sizeof(header);
        if(ntiles){
            assert(restarted.p[ri++]==255 && restarted.p[ri++]==208+(ntiles-1)%8);
        }
        assert(ri+n<=restarted.n-2 && !memcmp(restarted.p+ri,scan,n));
        ri+=n;
        if(peak<tile.n)peak=tile.n;
        sum+=tile.n;
        assert(piece39(&s,ntiles++,scan,n,unity));
        free(tile.p);
    }
    assert(end39(&s) && ri==restarted.n-2);
    printf("{\"width\":%d,\"unity\":%d,\"tiles\":%u,\"peak\":%u,\"tile_sum\":%u,\"restart_size\":%lu,",
           width,unity,ntiles,peak,sum,restarted.n);
    free(restarted.p);
    if(!unity)assert(count==q95.n && !memcmp(q95.p,dest,count));
    if(unity && width==5184){
        struct blob result={dest,count};
        oracle(lossless,result,q95);
        read_plane(result,work);
        uint64_t sq=0,orig_sq=0,q95_sq=0,abs_sum=0;
        unsigned high=0;
        for(unsigned i=0;i<SIZE;i++){
            unsigned a=abs(work[i]-reference[i]);
            int b=work[i]-src[i],c=reference[i]-src[i];
            sq+=a*a;abs_sum+=a;orig_sq+=b*b;q95_sq+=c*c;
            if(a>high)high=a;
        }
        printf("\"vs_q95_mse\":%.9f,\"vs_q95_mae\":%.8f,\"vs_q95_max\":%u,\"vs_uyvy_mse\":%.9f,\"q95_mse\":%.9f,",
               (double)sq/SIZE,(double)abs_sum/SIZE,high,(double)orig_sq/SIZE,(double)q95_sq/SIZE);
    }
    printf("\"joined_size\":%u,\"scan_bytes\":%u}",count,count-(unsigned)sizeof(header)-4);
}

int main(int argc,char **argv){
    assert(argc==2);
    FILE *f=fopen(argv[1],"rb");assert(f);
    for(int y=0;y<H;y++) {
        u8 row[2*W];assert(fread(row,1,sizeof(row),f)==sizeof(row));
        for(int i=0;i<W;i+=2) {
            int k=y*W+i;
            src[k]=row[2*i+1];src[k+1]=row[2*i+3];
            src[W*H+k/2]=row[2*i]^128;src[W*H*3/2+k/2]=row[2*i+2]^128;
        }
    }
    assert(fgetc(f)==EOF && !ferror(f));fclose(f);
    for(int i=0;i<64;i++)one[i]=1;
    struct blob q95=compress_band(0,0,W,H,0,0),unity=compress_band(0,0,W,H,1,0);
    read_plane(q95,reference);
    struct blob first=compress_band(0,0,W,8,1,0);
    test_bad(first.p+sizeof(header)+2,first.n-sizeof(header)-4);
    free(first.p);
    printf("{\"direct_q95\":%lu,\"direct_ones\":%lu,\"state_bytes\":%zu,\"tests\":[",
           q95.n-sizeof(header)-4,unity.n-sizeof(header)-4,sizeof(struct bands39));
    for(int u=0;u<2;u++)for(int i=0;i<2;i++){
        if(u || i)putchar(',');
        compare(i?W:1728,u,q95,unity);
    }
    puts("]}");
    free(q95.p);free(unity.p);
    return 0;
}
