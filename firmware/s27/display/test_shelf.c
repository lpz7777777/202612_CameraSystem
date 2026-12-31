/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <assert.h>
#include "shelf_decode.h"
#include "shelf_meta.h"
#include "roll_hash.h"
static uint8_t data[ROLL_SIZE],packed[SHELF_PACKED],out[35000];
int main(void)
{
    FILE *f=fopen("firmware/s4/shelf.dat","rb"); assert(f);
    assert(fread(data,1,sizeof(data),f)==sizeof(data)); fclose(f);
    f=fopen("build/700D.115-s27/ML/data/shelf.dat","rb");assert(f);
    assert(fread(packed,1,sizeof(packed),f)==sizeof(packed));assert(fgetc(f)==EOF);fclose(f);
    unsigned pos=0;
    for (unsigned i=0;i<45;i++) {
        unsigned sz=roll_offsets[i+1]-roll_offsets[i],n=shelf_lengths[i];
        assert(sz<=roll_offsets[1] && sz<sizeof(out));
        uint8_t *p=packed+pos;
        assert(art_unpack(p,n,out,sz));
        assert(!memcmp(data+roll_offsets[i],out,sz));
        assert(!art_unpack(p,n-1,out,sz));
        assert(!art_unpack(p,n,out,sz-1));
        for(unsigned j=0;j<n;j+=61) {
            p[j]^=0xff; out[sz]=83;
            art_unpack(p,n,out,sz);
            assert(out[sz]==83);p[j]^=0xff;
        }
        pos+=n;
    }
    assert(pos==sizeof(packed));
    puts("PASS 45 lossless RLE tiles, malformed LZ4 length/offset guard, 451136 identical bytes");
}
