# SPDX-License-Identifier: GPL-2.0-or-later
"""EOS 700D.115 Studio S20. Apply after the S19 live overlay."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1] / "firmware/s20"
src = Path("src")
for part in ("cr2_preview.inc","cr2_layout.h"):
    shutil.copyfile(root/part,src/part)


def edit(name, old, new, n=1):
    path=src/name
    code=path.read_text()
    if code.count(old)!=n:
        raise RuntimeError((name,old,code.count(old)))
    path.write_text(code.replace(old,new))


lab="lab.inc"
edit(lab, 'static CONFIG_INT("studio.lab.auto",studio_lab_auto,1);', '''static CONFIG_INT("studio.lab.auto",studio_lab_auto,1);
static CONFIG_INT("studio.lab.raw",studio_lab_raw,1);
static volatile unsigned cr_progress,cr_recovery;''')
edit(lab,"unsigned token,enqueued,identity,wide;", "unsigned token,enqueued,identity,wide,cr_mode;")

# The RAW is eligible only when both paths were vacant in a generation
# before this capture. RAW+JPEG selection is a per-shot property.
shot="lab_shot.inc"
edit(shot,"struct lab_mark {unsigned key,serial,id,token;};",'''static volatile unsigned lab_raw_mode;
struct lab_mark {unsigned key,serial,id,token,cr_mode;};''')
edit(shot,"        lab_shot_token=lab_cancel;",'''        lab_shot_token=lab_cancel;
        lab_raw_mode=!studio_lab_raw?0:pic_quality==PICQ_RAW_JPG_LARGE_FINE?1:2;''')
edit(shot,"    m->token=lab_shot_token;","    m->token=lab_shot_token;\n    m->cr_mode=lab_raw_mode;")
edit(shot,"armed=0,mask=0,checked=0", "armed=0,mask=0,raw_mask=0,checked=0")
edit(shot,"base=mask=checked=collected=0;", "base=mask=raw_mask=checked=collected=0;")
edit(shot,"base=checked=mask=0;","base=checked=mask=raw_mask=0;",2)
edit(shot,"checked=mask=collected=0;","checked=mask=raw_mask=collected=0;")
edit(shot,"                    memcpy(j.path,name,30);",'''                    j.cr_mode=exact?mark.cr_mode:lab_raw_mode;
                    if (j.cr_mode && !(raw_mask&(1u<<k))) j.cr_mode=2;
                    memcpy(j.path,name,30);''')
edit(shot,"                mask=count==32?0:mask>>count;",'''                mask=count==32?0:mask>>count;
                raw_mask=count==32?0:raw_mask>>count;''')
edit(shot,"            int empty=!lab_exists(probe);",'''            int empty=!lab_exists(probe);
            memcpy(probe+25,".CR2",5);
            int raw_empty=empty && !lab_exists(probe);
            memcpy(probe+25,".JPG",5);''')
edit(shot,"            if (empty) mask|=1u<<checked;",'''            if (empty) mask|=1u<<checked;
            if (raw_empty) raw_mask|=1u<<checked;''')
edit(shot,"then at most one new probe per shot","check both names per shot")

edit("studio_tools.inc",'      .help="Back up and develop newly captured JPEGs." },','''      .help="Back up and develop newly captured JPEGs." },
    { .name="CR2 film preview", .priv=&studio_lab_raw, .max=1, .icon_type=IT_BOOL,
      .help="New RAW + L Fine pairs. Keep original CR2 in BACKUP. Uses extra space." },''')
edit("lab_errors.inc","check,publish,paired;", "check,publish,paired,raw,raw_ms;")
edit("lab_errors.inc","S19.LOG","S20.LOG")
edit("lab_errors.inc","S19 %s","S20 %s")
edit("lab_errors.inc","char line[464]","char line[576]")
edit("lab_errors.inc","paired=%d queue=", "paired=%d raw=%d rawms=%d queue=")
edit("lab_errors.inc","lab_diag.paired,lab_diag.start-", "lab_diag.paired,lab_diag.raw,lab_diag.raw_ms,lab_diag.start-")

edit(lab,'#include "pause.inc"','#include "pause.inc"\n#include "cr2_preview.inc"')
edit(lab,"            lab_diag.paired=!!lab_exists(raw_path);",'''            lab_diag.paired=!!lab_exists(raw_path);
            if (lab_diag.paired && j->cr_mode && studio_lab_raw && !cr_recovery)
            {
                milestone=get_ms_clock();
                cr_progress=1;
                lab_refresh();
                lab_diag.raw=j->cr_mode==1 && w==5184 && h==3456
                    ? cr_develop(j,raw_path,io.written,io.checksum) : 2;
                if (lab_diag.raw==CR_RECOVER) cr_recovery=1;
                lab_diag.raw_ms=(unsigned)get_ms_clock()-milestone;
                cr_progress=0;
            }''')
edit(lab,"    if (s==2) return (2+studio_lab_progress/5) | (count<<8);",'''    unsigned step=cr_progress;
    if (s==2 && step) return (30+(step-1)/5) | (count<<8);
    if (s==2) return (2+studio_lab_progress/5) | (count<<8);''')
edit(lab,"    return s==3?23:s==8?24:25|(lab_error<<8);",'''    if (s==3 && lab_diag.raw>1) return lab_diag.raw==12?28:27;
    return s==3?23:s==8?24:25|(lab_error<<8);''')
edit(lab,'        case 2:if (lab_wait==3) return "Return to standby to finish";','''        case 2:if (lab_wait==3) return "Return to standby to finish";
               if (cr_progress) return "Writing CR2 preview";''')
edit(lab,'rbf_translate(lab_diag.paired?"JPEG saved. PLAY may show RAW":"Saved copy")','''rbf_translate(
                   lab_diag.raw==1?"JPEG and CR2 preview saved":
                   lab_diag.raw==12?"Check RAW backup":
                   lab_diag.raw>1?"JPEG only. Check log":
                   lab_diag.paired?"JPEG saved. PLAY may show RAW":"Saved copy")''')
edit("panel.inc",'        else if (code==25) snprintf(text,sizeof(text),"LUT E%02d",count);','''        else if (code>=30)
        {
            if (count>1) snprintf(text,sizeof(text),"CR2 +%d",count-1);
            else snprintf(text,sizeof(text),"CR2 %d%%",(code-30)*5);
        }
        else if (code==27 || code==28) snprintf(text,sizeof(text),"%s",code==27?"JPG OK":"RAW !");
        else if (code==25) snprintf(text,sizeof(text),"LUT E%02d",count);''')
edit("panel.inc","limit,0,code>=25?COLOR_ORANGE:","limit,0,code>=25 && code<30?COLOR_ORANGE:")

edit(lab,"    int s=studio_lab_state;", "    if (cr_recovery) return 28;\n    int s=studio_lab_state;")
edit(lab,"    int state=studio_lab_state;", '    if (cr_recovery) return "Check RAW backup";\n    int state=studio_lab_state;')
