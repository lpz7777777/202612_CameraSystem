/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host only. No image writes. See test_layout.py for the standalone runner. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cr2_layout.h"

#define REQUIRE(test) do { if (!(test)) { \
    fprintf(stderr, "Failed at %d: %s\n", __LINE__, #test); exit(1); } } while (0)
enum { PAGE=4096, WINDOW=69632, HEADER=WINDOW+PAGE };

static void reject(const unsigned char *h,unsigned size)
{
    struct cr_layout out={1,2,3,4,5,6};
    REQUIRE(!cr_parse_split(h,PAGE,h+WINDOW,PAGE,size,&out));
    REQUIRE(!cr_parse(h,HEADER,size,&out));
    REQUIRE(out.pos_field==1 && out.len_field==2 && out.old_pos==3 &&
            out.old_len==4 && out.raw_pos==5 && out.raw_len==6);
}

static void corruptions(unsigned char *h,unsigned size,struct cr_layout s)
{
    struct cr_layout got;
    REQUIRE(!cr_parse(NULL,HEADER,size,&got));
    REQUIRE(!cr_parse(h,HEADER,size,NULL));
    REQUIRE(!cr_parse_split(h,PAGE,NULL,PAGE,size,&got));
    REQUIRE(!cr_parse(h,71891,size,&got));
    REQUIRE(!cr_parse_split(h,3311,h+WINDOW,PAGE,size,&got));
    REQUIRE(!cr_parse_split(h,PAGE,h+WINDOW,2259,size,&got));
    REQUIRE(!cr_parse_split(h,PAGE,h+WINDOW,PAGE,size,NULL));
    reject(h,size-1);
    reject(h,size+1);
    reject(h,~0u);
    reject(h,0);
    /* Duplicate known entry IDs in each directory. */
    const unsigned dirs[]={16,71582,71612,71796};
    for (unsigned i=0;i<4;i++)
    {
        unsigned char *p=h+dirs[i]+2;
        unsigned char saved[12];
        memcpy(saved,p+12,12);
        memcpy(p+12,p,12);
        reject(h,size);
        memcpy(p+12,saved,12);
    }
    /* Corrupt header, offsets, versions, model, types, directory links,
     * payload aliases, dimensions and component sizes. */
    const unsigned bytes[]={0,4,8,12,16,26,38,78,80,90,92,94,98,114,116,118,
                            122,234,238,244,256,264,532,648,1090,1102,1741,
                            71582,71584,71592,71596,71608,71612,71622,71682,
                            71718,71770,71774,71796,71818,71830,71866,71882,71886};
    for (unsigned i=0;i<sizeof(bytes)/sizeof(bytes[0]);i++)
    {
        h[bytes[i]]^=0x80;
        reject(h,size);
        h[bytes[i]]^=0x80;
    }
    const unsigned fields[]={98,122,71604,71682,71818,71830};
    for (unsigned i=0;i<sizeof(fields)/sizeof(fields[0]);i++)
    {
        unsigned char *p=h+fields[i];
        unsigned prev=cr_lay_u32(p);
        cr_put32(p,~0u);
        reject(h,size);
        cr_put32(p,0);
        reject(h,size);
        cr_put32(p,prev);
    }
    /* Model an interrupted append, then a completed redirection. Neither
     * may be used as the source for a second publication. */
    reject(h,size+7000000);
    cr_put32(h+s.pos_field,size);
    cr_put32(h+s.len_field,7000000);
    reject(h,size+7000000);
    cr_put32(h+s.pos_field,s.old_pos);
    cr_put32(h+s.len_field,s.old_len);
    REQUIRE(cr_parse(h,HEADER,size,&got));
}

static void stream(FILE *fp,unsigned pos,unsigned bytes,int raw)
{
    unsigned char p[512];
    REQUIRE(!fseek(fp,(long)pos,SEEK_SET));
    REQUIRE(fread(p,1,sizeof(p),fp)==sizeof(p));
    if (raw)
    {
        REQUIRE(cr_raw_sof(p,98) && !cr_raw_sof(p,97));
        p[74]^=1;
        REQUIRE(!cr_raw_sof(p,sizeof(p)));
    }
    else
    {
        REQUIRE(cr_preview_sof(p,155) && !cr_preview_sof(p,154));
        p[140]^=1;
        REQUIRE(!cr_preview_sof(p,sizeof(p)));
    }
    REQUIRE(!fseek(fp,(long)(pos+bytes-2),SEEK_SET));
    REQUIRE(fread(p,1,2,fp)==2 && p[0]==255 && p[1]==217);
}

int main(int argc,char **argv)
{
    REQUIRE(argc>=3 && (argc%2)==1);
    unsigned n=(unsigned)argc/2;
    unsigned char (*jpeg)[PAGE]=calloc(n,PAGE);
    REQUIRE(jpeg);
    for (unsigned i=0;i<n;i++)
    {
        FILE *fp=fopen(argv[2+i*2],"rb");
        REQUIRE(fp && fread(jpeg[i],1,PAGE,fp)==PAGE);
        fclose(fp);
    }
    unsigned writable=0;
    for (unsigned i=0;i<n;i++)
    {
        unsigned char buf[HEADER+1],*h=buf+1;
        FILE *fp=fopen(argv[1+i*2],"rb");
        REQUIRE(fp && fread(h,1,HEADER,fp)==HEADER);
        REQUIRE(!fseek(fp,0,SEEK_END));
        long actual=ftell(fp);
        REQUIRE(actual>HEADER && actual<=64*1024*1024);
        unsigned size=(unsigned)actual;
        struct cr_layout s,t;
        REQUIRE(cr_parse(h,HEADER,size,&s));
        REQUIRE(cr_parse_split(h,PAGE,h+WINDOW,PAGE,size,&t));
        REQUIRE(!memcmp(&s,&t,sizeof(s)) && s.pos_field==98 && s.len_field==122);
        REQUIRE(s.raw_pos+s.raw_len==size);
        stream(fp,s.old_pos,s.old_len,0);
        stream(fp,s.raw_pos,s.raw_len,1);
        fclose(fp);
        corruptions(h,size,s);
        int current=h[1741]=='5';
        writable+=(unsigned)current;
        for (unsigned j=0;j<n;j++)
            REQUIRE(cr_pair_matches(h,PAGE,jpeg[j],PAGE)==(current && i==j));
        REQUIRE(!cr_pair_matches(h,PAGE,jpeg[i],3213));
        REQUIRE(!cr_pair_matches(h,3311,jpeg[i],PAGE));
        const unsigned positions[]={0,176,610,850,1622,1678,3213};
        for (unsigned j=0;j<sizeof(positions)/sizeof(positions[0]);j++)
        {
            jpeg[i][positions[j]]^=1;
            REQUIRE(!cr_pair_matches(h,PAGE,jpeg[i],PAGE));
            jpeg[i][positions[j]]^=1;
        }
    }
    free(jpeg);
    printf("PASS %u files, %u matching 1.1.5 pairs, %u legacy exclusions, "
           "%u wrong-photo rejections, truncation, duplicate tags, corruption and repeated append\n",
           n,writable,n-writable,n*(n-1));
    return 0;
}
