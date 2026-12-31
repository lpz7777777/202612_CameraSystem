/* SPDX-License-Identifier: GPL-2.0-or-later
 * Keep only the relocated JSTREAM image, like ML's CONFIG_TCC_UNLOAD.
 * tcc_delete owns the linker, never the caller-supplied relocation block.
 * Only the film worker calls this, after size and checksum verification. */
#include "mem.h"
void *studio_lab_link(char *path,void **image,int *stage)
{
    *image=0;
    *stage=44;
    TCCState *state=tcc_new();
    if (!state) return 0;
    tcc_set_options(state,"-nostdlib");
    if (module_load_symbols(state,MAGIC_SYMBOLS)<0) goto fail;
    *stage=45;
    if (tcc_add_file(state,path)<0) goto fail;
    int bytes=tcc_relocate(state,NULL);
    if (bytes<=0 || bytes>192*1024) goto fail;
    *stage=60;
    *image=__mem_malloc(bytes,MEM_LAB_CODE,__FILE__,__LINE__);
    if (!*image) goto fail;
    *stage=45;
    if (tcc_relocate(state,*image)>=0) return state;
    free(*image);
    *image=0;
fail:
    tcc_delete(state);
    return 0;
}
