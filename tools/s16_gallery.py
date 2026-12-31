"""Apply to clean S15a tree after runtime and live view integration."""
from pathlib import Path
import shutil

src = Path("src")
gallery = Path(__file__).resolve().parents[1]/"firmware/s16/gallery"
for f in gallery.glob("*.inc"):
    shutil.copyfile(f,src/f.name)

def edit(name,*pairs):
    path=src/name
    text=path.read_text()
    for old,new in pairs:
        if text.count(old)!=1:
            raise ValueError((name,old,text.count(old)))
        text=text.replace(old,new)
    path.write_text(text)

edit("lab.inc",('    __typeof__(&js_preview_open) preview_open;', '''    __typeof__(&js_preview_open) preview_open;
    __typeof__(&js_preview_open) detail_open;
    int (*detail_skip)(void *,unsigned);
    int (*tile_open)(void *,unsigned,js_read_fn,void *,unsigned char *);'''),
    ('    BIND_JPEG(preview_open,js_preview_open);','''    BIND_JPEG(preview_open,js_preview_open);
    lab_jpeg.detail_skip=(__typeof__(lab_jpeg.detail_skip))module_get_symbol(handle,"js_detail_skip");
    lab_jpeg.detail_open=(__typeof__(lab_jpeg.detail_open))module_get_symbol(handle,"js_detail_open");
    lab_jpeg.tile_open=(__typeof__(lab_jpeg.tile_open))module_get_symbol(handle,"js_tile_open");'''),
    ('if (!lab_jpeg.palette ||', 'if (!lab_jpeg.detail_open || !lab_jpeg.tile_open || !lab_jpeg.palette ||'),
    ('lab_cache_end(&cache,io.headsum);','lab_cache_end(&cache,io.headsum,io.written,io.checksum);'))
edit("lab_errors.inc",('ML/FILM/S15.LOG','ML/FILM/S16.LOG'),('"S15 %s film=', '"S16 %s film='))
# Preserve the PV14 size and layout. The new record lives entirely in the
# unused prefix of the newly-created cache. No write to a historical file.
edit("cache.inc",('    int owned,ready;', '    int owned,ready;\n    unsigned char first[512];'),
    ('    c->slot=pview_total%PVIEW_MAX;', '''    unsigned seq=0;
    for (int i=21;i<25;i++) seq=seq*10+(j->path[i]-'0');
    c->slot=(seq-1)%PVIEW_MAX;'''),
    ('            if (FIO_WriteFile(c->fp,c->dma,c->used)', '''            if (c->rows*PV_LINE+PV_HEADER<c->capacity)
                memcpy(c->first,c->dma,512);
            if (FIO_WriteFile(c->fp,c->dma,c->used)'''),
    ('static void lab_cache_end(struct lab_cache *c,unsigned head)',
     'static void lab_cache_end(struct lab_cache *c,unsigned head,unsigned bytes,unsigned sum)'),
    ('    c->used=0;\n    FIO_CloseFile(c->fp);c->fp=0;', '''    c->used=0;
    if (head && c->rows==PVIEW_H && !memcmp(c->first,pv_magic,16) &&
        !lab_stopping() && FIO_SeekSkipFile(c->fp,0,SEEK_SET)==0)
    {
        memcpy(c->dma,c->first,512);
        unsigned data[]={0x36315650,bytes,head,sum,c->hash};
        memcpy(c->dma+64,data,sizeof(data));
        unsigned stamp=lab_sum(2166136261u,c->dma,84);
        memcpy(c->dma+84,&stamp,4);
        if (FIO_WriteFile(c->fp,c->dma,512)!=512) {lab_cache_drop(c);return;}
    }
    FIO_CloseFile(c->fp);c->fp=0;'''))
p=src/"play.inc"
s=p.read_text()
s=s[:s.index('int studio_lab_play_event(')]+'#include "album.inc"\n\n'+s[s.index('/* Only touch the known'):]
s=s[:s.index('static void pview_label(')]+'''#include "gallery.inc"
#include "gallery_ui.inc"
#include "viewer.inc"
'''
p.write_text(s)
edit("play.inc",
    ('struct pv_frame {unsigned char *part[PV_PARTS];};',"""extern void *studio_view_take(void);
extern void studio_lv_release(void *);
struct pv_frame {unsigned char *part[PV_PARTS];void *loan;};"""),
    ('static void pv_free(struct pv_frame *frame)\n{',"""static void pv_free(struct pv_frame *frame)
{
    if (frame->loan)
    {
        studio_lv_release(frame->loan);
        memset(frame,0,sizeof(*frame));
        return;
    }"""),
    ('    if (frame->part[0]) return 1;',"""    if (frame->part[0]) return 1;
    /* The dashboard is suspended while PLAY owns the LCD. Reuse its
     * slab without any further allocation, or fall back to stripes. */
    if (!optional && PV_PARTS*PV_PART<=720*480*2)
    {
        frame->loan=studio_view_take();
        if (frame->loan)
        {
            for (int i=0;i<PV_PARTS;i++)
                frame->part[i]=(unsigned char *)frame->loan+i*PV_PART;
            return 1;
        }
    }"""),
    ('free(frame->part[i]);','studio_rt_free(frame->part[i]);'),
    ('void *p=__mem_malloc(PV_PART,MEM_LAB_PIN,__FILE__,__LINE__);','void *p=studio_rt_alloc(optional==2?ST_RT_PRELOAD:ST_RT_VIEW,PV_PART,MEM_LAB_PIN);'),
    ('if (!p && !optional) p=lab_alloc(PV_PART);','if (!p && !optional) p=studio_rt_alloc(ST_RT_VIEW,PV_PART,MEM_LAB);'),
    ('if (pview_leave || pview_pos!=(int)s->pos || !pview_allowed() ||','if (!pv_reading() || pview_pos!=(int)s->pos ||'),
    ('if (pview_leave || pview_pos!=pos || !pview_allowed()) goto done;', 'if (!pv_reading() || pview_pos!=pos) goto done;'),
    ('if (pview_leave || (int)r.pos!=pview_pos || !pview_allowed()) return 0;', 'if (!pv_reading() || (int)r.pos!=pview_pos) return 0;'),
    ('if (pview_leave || !pview_allowed() ||\n            !lab_jpeg.read', 'if (!pv_reading() ||\n            !lab_jpeg.read'),
    ('r.io.written==item->bytes &&','(!item->checksum || r.io.written==item->bytes) &&'),
    ('r.io.checksum==item->checksum &&', '(!item->checksum || r.io.checksum==item->checksum) &&'),
    ('dma=__mem_malloc(capacity,MEM_DMA|MEM_LAB,__FILE__,__LINE__);','dma=pv_mem(capacity,MEM_DMA);'),
    ('r.io.dma=__mem_malloc(r.io.capacity,MEM_DMA|MEM_LAB,__FILE__,__LINE__);','r.io.dma=pv_mem(r.io.capacity,MEM_DMA);'),
    ('else r.io.dma=lab_dma();','else r.io.dma=pv_mem(JS_CHUNK_BYTES,MEM_DMA);'),
    ('void *raw=lab_alloc(JS_PREVIEW_BYTES+8+3*PVIEW_W);','void *raw=pv_mem(JS_PREVIEW_BYTES+8+3*PVIEW_W,0);'),
    ('free(dma);','studio_rt_free(dma);'),('free(raw);','studio_rt_free(raw);'),('free(r.io.dma);','studio_rt_free(r.io.dma);'))

