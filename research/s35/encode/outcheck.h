/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only 1728x8 standalone 4:2:2 SOF0 candidate validator. Included once
 * after S30 stitch.c. The caller supplies stable, inaccessible-to-DMA bytes.
 * No output, no allocation. This is NOT proof of ownership or pixel identity. */
enum { OUT_W = 1728, OUT_LIMIT = 128587, OUT_CAP = 131072, OUT_PAD = 4096 };
enum verdict { VALID, WRONG_LENGTH, WRONG_PADDING, WRONG_HEADER, WRONG_BITS, WRONG_PIXELS };
static enum verdict check_codec_bytes(const unsigned char *guarded, unsigned allocated,
                                      unsigned produced, unsigned counter)
{
    if (!guarded || allocated != OUT_CAP + 2 * OUT_PAD ||
        produced != counter || produced <= sizeof(header)+4 || produced > OUT_LIMIT)
        return WRONG_LENGTH;
    const unsigned char *b=guarded+OUT_PAD;
    for (unsigned i=0; i<OUT_PAD; i++)
        if (guarded[i]!=0x5a || b[OUT_CAP+i]!=0x5a) return WRONG_PADDING;
    if (b[0]!=255 || b[1]!=216 || b[produced-2]!=255 || b[produced-1]!=217)
        return WRONG_HEADER;
    /* Exact whitelisted profile except for fixed SOF height and width. */
    for (unsigned i=0;i<sizeof(header);i++){
        unsigned wanted=i==AT_HEIGHT?0:i==AT_HEIGHT+1?8:
            i==AT_HEIGHT+2?OUT_W>>8:i==AT_HEIGHT+3?OUT_W&255:header[i];
        if (b[2+i]!=wanted) return WRONG_HEADER;
    }
    struct reader r={b+2+sizeof(header),b+produced-2,0,0,0};
    int pred[3]={0};
    for (unsigned m=0;m<OUT_W/16;m++){
        if (!block(&r,NULL,pred,0,0)||!block(&r,NULL,pred,0,0)||
            !block(&r,NULL,pred+1,1,0)||!block(&r,NULL,pred+2,2,0)) return WRONG_BITS;
    }
    if (r.p!=r.end || r.available>=8 || ((~r.word)&((1u<<r.available)-1)))
        return WRONG_BITS;
    return VALID;
}
