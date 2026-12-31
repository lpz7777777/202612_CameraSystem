/* SPDX-License-Identifier: GPL-2.0-or-later */
#define BAND_HOST
#include "../band.c"
static byte *pool[9];
static unsigned count,meta[3];
static unsigned now39(void){return counter;}
static unsigned small(void){return bad==11 && count>1?20479:24000;}
static unsigned heap(void){return 1400000;}
static void tick(unsigned n){counter+=n*1000;}
static int permit(void){return bad!=12 || !num;}
static unsigned *suite(void *p,unsigned n){assert(p==sess.slab[0].src && n==IN39);meta[1]=n;meta[2]=1;return meta;}
static int source(byte *p){assert(p==sess.slab[0].src);return bad!=10;}
static void *alloc(unsigned n,int dma){
    assert(n<=1048000 && count<9);
    if(bad==8 && count==6)return NULL;
    assert((count<7)==dma);
    return pool[count++]=malloc(n);
}
static void skip(void *p){assert(p==sess.work || p==sess.rgb);}
static void *lut(unsigned id,unsigned *len){
    if(bad==13)return 0;
    byte *v=malloc(*len=FILM_BIN_SIZE);
    char name[100];
    snprintf(name,sizeof name,"build/700D.115-s39/ML/FILM/%02u.BIN",id);
    read39(name,v,*len);
    return v;
}
int main(int argc,char **argv){
    assert(argc==2);
    where=argv[1];
    const unsigned expect[]={0,13,14,16,17,14,37,38,21,2,25,20,15,32};
    for(bad=0;bad<sizeof(expect)/sizeof(unsigned);bad++){
        memset(&sess,0,sizeof sess);
        sess.api=(struct ops39){alloc,tick,now39,permit,suite,source,lut,free,skip,small,heap};
        count=counter=lock=ref=freed=num=fail=0;paused=65536;
        s39_run(&sess);
        printf("mock %u fail %u submits %u returned %u released %u\n",bad,sess.r.fail,num,freed,sess.r.released);
        assert(sess.r.fail==expect[bad]);
        if(!bad)assert(sess.r.encoded==12 && sess.r.graded==10 && sess.r.decoded && num==13 && freed==13 && sess.r.released && !ref);
        if(bad==1 || bad==2 || bad==3 || bad==5 || bad==12)assert(!sess.r.released && ref && num==1);
        if(bad==1)assert(freed==0);
        if(bad>=8 && bad<12)assert(!ref && !num);
        for(unsigned i=0;i<count;i++)free(pool[i]);
    }
    puts("PASS S39 band 10 stocks/12 encodes, 13 failure injections");
    return 0;
}
