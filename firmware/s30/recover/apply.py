"""S30.2: recover a complete private package only on the first physical SET."""
from pathlib import Path
def edit(file,old,new):
    p=Path('src')/file
    s=p.read_text()
    assert s.count(old)==1,old
    p.write_text(s.replace(old,new))

u='studio_update.inc'
edit(u,'static unsigned sl_received(void)', 'static volatile unsigned sl_fault;\nstatic unsigned sl_received(void)')
edit(u,'    if (!sl_card() || sl_busy() || sl_complete || q_review || battery_level_bars<2) return 0;','''    sl_fault=0;
    if (!sl_card()) {sl_fault=1;return 0;}
    if (sl_busy()) {sl_fault=2;return 0;}
    if (sl_complete) {sl_fault=3;return 0;}
    if (q_review) {sl_fault=4;return 0;}
    if (battery_level_bars<2) {sl_fault=5;return 0;}''')
edit(u,'    if (!is_dir(SL_DIR)) return 0;', '    if (!is_dir(SL_DIR)) {sl_fault=6;return 0;}')
edit(u,'            if (FIO_GetFileSize(SL_PACKAGE,&size) || size>SL_MAX_BYTES || sl_busy()) return 0;',
     '            if (FIO_GetFileSize(SL_PACKAGE,&size) || size>SL_MAX_BYTES || sl_busy()) {sl_fault=7;return 0;}')
edit(u,'            if (!lab_vacant(SL_PACKAGE)) return 0;', '            if (!lab_vacant(SL_PACKAGE)) {sl_fault=8;return 0;}')
edit(u,'    if (FIO_GetFileSize(SL_PACKAGE,&size) || !size || size!=sl_rx || size!=sl_total) return SL_BAD;',
'''    int recover=!apply && !sl_rx && !sl_total;
    if (FIO_GetFileSize(SL_PACKAGE,&size)) return recover?SL_NONE:SL_BAD;
    if (size<124 || size>SL_MAX_BYTES ||
        (!recover && (size!=sl_rx || size!=sl_total))) return SL_BAD;''')
edit(u,'    if (!apply) return SL_CHECKED;','''    if (!apply)
    {
        /* This point is reached only with a validated, complete archive
         * and every current destination matched to its old digest. */
        if (recover) {sl_rx=size;sl_total=size;}
        return SL_CHECKED;
    }''')
edit(u,'if (sl_complete || !sl_total || sl_rx!=sl_total)', 'if (sl_complete || sl_rx!=sl_total)')
edit(u,'    int apply=sl_state==SL_CHECKED &&','    int apply=sl_total && sl_state==SL_CHECKED &&')
edit(u,'default: MENU_SET_VALUE("No package");', 'default: MENU_SET_VALUE("%s",sl_state==SL_NONE && !sl_stamp?"SET: Check":"No package");')
t='studio_link.inc'
p=Path('src')/t
assert p.read_text().count('S30.1')==2
p.write_text(p.read_text().replace('S30.1','S30.2'))
edit(t,r'\"file\":%d}',r'\"file\":%d,\"io\":%d}')
edit(t,'get_shooting_card()->file_number:0);','get_shooting_card()->file_number:0,sl_fault);')
