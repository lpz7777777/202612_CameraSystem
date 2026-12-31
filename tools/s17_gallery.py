"""Apply only after the S16 overlay in a disposable source tree."""
from pathlib import Path
import shutil

root=Path(__file__).resolve().parents[1]/"firmware/s17/gallery"
src=Path("src")
def edit(name,*pairs):
    f=src/name
    data=f.read_text()
    for a,b in pairs:
        if data.count(a)!=1: raise ValueError((name,a,data.count(a)))
        data=data.replace(a,b)
    f.write_text(data)

edit("lab.inc",
     ('    __typeof__(&js_preview_open) detail_open;', '''    __typeof__(&js_preview_open) detail_open;
    int (*scaled_open)(void *,unsigned,js_read_fn,void *,unsigned *,unsigned *,unsigned);
    int (*window)(void *,unsigned,unsigned);'''),
     ('    lab_jpeg.detail_skip=', '''    lab_jpeg.scaled_open=(__typeof__(lab_jpeg.scaled_open))module_get_symbol(handle,"js_scaled_open");
    lab_jpeg.window=(__typeof__(lab_jpeg.window))module_get_symbol(handle,"js_detail_window");
    lab_jpeg.detail_skip='''),
     ('module_get_symbol(handle,"pv_bitmap")','module_get_symbol(handle,"pv_bitmap720")'),
     ('if (!lab_jpeg.detail_open ||','if (!lab_jpeg.scaled_open || !lab_jpeg.detail_open ||'))
edit("lab_errors.inc",("ML/FILM/S16.LOG","ML/FILM/S17.LOG"),('"S16 %s film=', '"S17 %s film='))
edit("album.inc",("static unsigned pv_request,pv_background;",'''static volatile unsigned pv_request,pv_background,pv_rows;
static volatile int pv_target;
static volatile unsigned pv_delivered,pv_quality,pv_ui_event;
static unsigned pv_ok,pv_cancelled,pv_bad,pv_timeout,pv_last_error,pv_cost,pv_joined;
static int pv_wanted(void)
{
    return pv_ticket==pv_request || (pv_background && pview_pos==pv_target && !pv_zoom);
}'''),
('return pv_ticket==pv_request && !pview_leave', 'return pv_wanted() && !pview_leave'),
('        pv_loaded=pv_detail=pv_tiles=pv_uses=0;', '''        pv_loaded=pv_detail=pv_tiles=pv_uses=0;
        pv_delivered=pv_quality=pv_ui_event=0;
        pv_ok=pv_cancelled=pv_bad=pv_timeout=pv_last_error=pv_cost=pv_joined=0;
        pview_hits=pview_fallbacks=0;'''),
('if (!pv_presented || (unsigned)(get_ms_clock()-pv_started)<250)', 'if ((unsigned)(get_ms_clock()-pv_started)<300)'),
('        if (key==BGMT_INFO) pv_info=(pv_info+1)%3;', '''        if (key==BGMT_INFO || (key==BGMT_PRESS_SET && !z))
        {
            pv_info=(pv_info+1)%3;
            ++pv_ui_event;
            lab_signal(LAB_VIEW);
            return 0;
        }'''),
('else if (key==BGMT_PRESS_SET) {if (z) z=0;else pv_info=(pv_info+1)%3;}','else if (key==BGMT_PRESS_SET) z=0;'),
('int mx=2592-(2592>>z),my=1728-(1728>>z);','int mx=2592-(z==3?360:2592>>z),my=1728-(z==3?240:1728>>z);'))

p=src/"play.inc"
s=p.read_text()
s=s[:s.index('/* Fit fragmented')]+'''/* Full 720x480 UYVY fits one shared slab, or 16 independent stripes.
 * PVIEW_W, PVIEW_H and PV_LINE remain the sizes of the PV14 disk format. */
enum { LCDW=720, LCDH=480, LCDLINE=1440, PV_ROWS=30, PV_PART=PV_ROWS*LCDLINE, PV_PARTS=LCDH/PV_ROWS };
'''+s[s.index('extern void *studio_view_take'):]
s=s[:s.index('struct pview_io {')]+s[s.index('/* A hit reads'):]
s=s[:s.index('static int pview_decode(')]+s[s.index('/* The first frame holds'):]
p.write_text(s)
edit("play.inc",
     ('(y%PV_ROWS)*PV_LINE','(y%PV_ROWS)*LCDLINE'),
     ('    FILE *fp=FIO_OpenFile(item->path','    unsigned hash=2166136261u;\n    FILE *fp=FIO_OpenFile(item->path'),
     ('    unsigned hash=2166136261u;\n    for (unsigned k=', '    for (unsigned k='),
     ('        pv_copy(image,k+skip-PV_HEADER,dma+skip,n-skip);','''        hash=lab_sum(hash,dma+skip,n-skip);
        pv_copy(image,k+skip-PV_HEADER,dma+skip,n-skip);'''),
     ('    for (int i=0;i<PV_PARTS;i++) hash=lab_sum(hash,image->part[i],PV_PART);\n',''),
     ('648x432 centre region','720x480 frame'),
     ('for (unsigned y=0;y<PVIEW_H;y++)','for (unsigned y=0;y<LCDH;y++)'),
     ('screen+(PVIEW_Y+y)*360+PVIEW_X/2','screen+y*360'),
     ('for (unsigned x=0;x<PVIEW_W/2;x++,image++)','for (unsigned x=0;x<LCDW/2;x++,image++)'))
p=src/"gallery.inc"
s=p.read_text()
s=s[:s.index('static void pv_tile_draw(')]+'''#include "sharp.inc"
'''+s[s.index('/* Read only the ordinary Canon'):]
p.write_text(s)
edit('gallery.inc',
    ('struct gallery_io {struct lab_io io;unsigned start,limit;};','''struct gallery_io {struct lab_io io;unsigned start,limit,expiry,check;};'''),
    ('    if (!pv_reading() || (unsigned)(get_ms_clock()-r->start)>45000) return -1;', '''    if (!pv_reading()) return -1;
    if ((unsigned)(get_ms_clock()-r->start)>90000u)
    {r->expiry=1;return -1;}'''),
    ('    r->io.written+=got;', '''    if (r->check) r->io.checksum=lab_sum(r->io.checksum,dest,got);
    r->io.written+=got;'''),
    ('    g->io.capacity=32768;\n    g->io.dma=pv_mem(g->io.capacity,MEM_DMA);', '''    g->io.capacity=65536;
    g->io.dma=pv_mem(g->io.capacity,MEM_DMA);
    if (!g->io.dma) {g->io.capacity=32768;g->io.dma=pv_mem(g->io.capacity,MEM_DMA);}'''))
for f in root.glob("*.inc"):
    shutil.copyfile(f,src/f.name)
