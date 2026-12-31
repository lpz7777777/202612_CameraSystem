#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Extend only the private temporary IJG adapter. No heap or callbacks from take()."""
from pathlib import Path

src = Path("jstream.c")
s = src.read_text()

def edit(old,new):
    global s
    if s.count(old)!=1: raise ValueError(old)
    s=s.replace(old,new)

edit("    unsigned char *next;", """    unsigned char *next;
    unsigned char *second; /* consumed at most once, never split one IJG object */""")
edit("    if (!n || n > s->remaining) stop(s);", """    if (!n) stop(s);
    if (n > s->remaining && s->second) {
        s->next=s->second;
        s->remaining=128u*1024u;
        s->second=NULL;
    }
    if (n>s->remaining) stop(s);""")
edit("static int begin(enum js_mode mode, void *arena, unsigned bytes,",
     "static int begin_regions(void *second, enum js_mode mode, void *arena, unsigned bytes,")
edit("    s->remaining = requested - offset;", """    s->second=second;
    s->remaining = (second ? 128u*1024u : requested) - offset;""")
edit("int js_open(void *arena, unsigned bytes, js_read_fn read, js_write_fn write,", """
static int begin(enum js_mode mode, void *arena, unsigned bytes, js_read_fn read, js_write_fn write,
                 void *opaque, unsigned *width, unsigned *height)
{
    return begin_regions(NULL,mode,arena,bytes,read,write,opaque,width,height);
}

/* Each region is independently pinned, 8-aligned and exactly 128 KiB.
 * Pass the first address as the normal handle for all subsequent calls. */
int js_open_pair(void *first, void *second, js_read_fn read, js_write_fn write,
                 void *opaque, unsigned *width, unsigned *height)
{
    uintptr_t x=(uintptr_t)first, y=(uintptr_t)second;
    if (!x || !y || ((x|y)&7u) || !write || (x>y ? x-y : y-x)<128u*1024u) return 0;
    return begin_regions(second,JS_NORMAL,first,256u*1024u,read,write,opaque,width,height);
}

int js_open(void *arena, unsigned bytes, js_read_fn read, js_write_fn write,""")
# JS_MEASURE is a host-test option. Never subtract pointers to different objects.
edit("    unsigned char *second;","""#ifdef JS_MEASURE
    unsigned char *measure_second;
#endif
    unsigned char *second;""")
edit("    s->second=second;", """    s->second=second;
#ifdef JS_MEASURE
    s->measure_second=second;
#endif""")
edit("    return (unsigned)(s->next - (const unsigned char *)s);", """    if (s->measure_second && !s->second) return 256u*1024u-s->remaining;
    return (unsigned)(s->next - (const unsigned char *)s);""")
thumb=Path("jthumbnail.inc")
h=thumb.read_text()
start=h.index("static void rewind_thumb(")
end=h.index("static int read_checked_thumb(",start)
h=h[:start]+"""struct thumb_mark {
    unsigned char *next,*second;
    unsigned remaining;
};
static void rewind_thumb(struct js_state *s,struct thumb_mark mark)
{
    s->next=mark.next;
    s->second=mark.second;
    s->remaining=mark.remaining;
}

"""+h[end:]
if h.count("unsigned char *mark = s->next;")!=2: raise ValueError("thumbnail scratch")
thumb.write_text(h.replace("unsigned char *mark = s->next;", "struct thumb_mark mark={s->next,s->second,s->remaining};"))
src.write_text(s)
