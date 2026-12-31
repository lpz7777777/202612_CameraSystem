"""S9 LCD regression on a temporary 700D. No edits to the shipping image.

S8's lens, exposure, touch and Q test cases plus independently observable
damage to the front LCD. No pixels are masked during image comparisons.
"""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

import run
import s8_dashboard_test as old
from s8_detect import dashboard
from studio_check import require

STOPS = [35,40,45,50,56,63,71,80,90,100,110,130,140,160,180,200,220,250,290,320,360]


def instrument(path, interrupt=False):
    old.instrument(path)
    text=path.read_text()
    # Allow the coverage overlay to stay on screen until a new test is selected.
    text=old.replace(text, '    if (test_probe && full)', '    if (test_probe && full && dash_canvas)')
    text=old.replace(text,'        unsigned bits = (test_full << 4) | test_partial;', '''        studio_bmp_target(dash_canvas);
        unsigned bits = (test_full << 4) | test_partial;''')
    a='620 + 10*bit, 12, 8, 8);'
    text=old.replace(text,a,a+'''
        studio_bmp_target(0);
        dash_copy(620,12,80,8);''')
    text=old.replace(text,'static volatile unsigned test_theme, test_case, test_stock;', '''
static volatile unsigned test_theme, test_case, test_stock;
static volatile unsigned test_damage, test_step, test_av_index;
static unsigned test_hold, test_when;
static const int test_stops[] = { STOPS };'''.replace('STOPS', ','.join(map(str,STOPS))))
    text=old.replace(text,'        if (key == BGMT_PRESS_SET) key = BGMT_TOUCH_1_FINGER;', '''
        if (key == BGMT_PRESS_LEFT)
        {
            test_damage = 1 + test_step++ % 3;
            studio_dashboard_changed();
            return 0;
        }
        if (key == BGMT_PLAY)
        {
            test_av_index = (test_av_index+1) % (COUNT(test_stops)+1);
            studio_dashboard_changed();
            return 0;
        }
        if (key == BGMT_PRESS_SET) key = BGMT_TOUCH_1_FINGER;''')
    text=old.replace(text,'    int full = handoff', '''
    if (test_av_index) d.av = test_stops[test_av_index-1];
    if (test_theme && test_damage && dash_visible && studio_front_held())
    {
        /* Expose the damage long enough for the host to record it.
         * Never touch the shadow copy. All sites miss S8's sentinels. */
        if (test_damage==1)
            bmp_fill(COLOR_RED,456,118,96,37);
        if (test_damage==2)
            bmp_fill(COLOR_RED,371,417,1,1);
        if (test_damage==3)
        {
            bmp_fill(COLOR_RED,2,248,716,1);
            test_case = 1;
        }
        test_damage=0;
        test_when=get_ms_clock();
        test_hold=1;
    }
    if (test_hold && get_ms_clock()-test_when < 550) return 1;
    test_hold=0;
    int full = handoff''')
    if interrupt:
        # Simulate the display transition signal after eight rows of each
        # narrow iris commit. Never mutate a Canon pointer, even in QEMU.
        surface=path.with_name("surface.inc")
        code=surface.read_text()
        code=old.replace(code,'static uint8_t *dash_canvas;', '''static volatile int break_copy, failed_yield;
static uint8_t *dash_canvas;''')
        code=old.replace(code,'        int offset = row*BMPPITCH+x;', '''        if (break_copy==1 && row==y+8 && w==260)
        {
            break_copy=2;
            dash_dial_budget=0;
            extern void studio_dashboard_before_flip(void);
            studio_dashboard_before_flip();
        }
        int offset = row*BMPPITCH+x;''')
        surface.write_text(code)
        text=old.replace(text,'    dash_dial_budget = 0;', '''    if (break_copy==2) failed_yield=1;
    dash_dial_budget = 0;''')
        text=old.replace(text,'            test_av_index = (test_av_index+1)', '''            break_copy=1;
            test_av_index = (test_av_index+1)''')
        text=old.replace(text,'    if (test_av_index) d.av = test_stops[test_av_index-1];','''    if (test_av_index) {
        d.av = test_stops[test_av_index-1];
        d.mm = 18;
    }''')
        text=old.replace(text,'        d.mm = 50;', '        d.mm = 18;')
        text=old.replace(text,'    dash_committed = 1;', '''    if (break_copy==1) failed_yield=1;
    if (break_copy==2 && full && dash_canvas && !failed_yield)
        break_copy=0;
    if (break_copy || failed_yield || !dash_canvas)
        bmp_fill(COLOR_RED,620,12,16,10);
    dash_committed = 1;''')
    path.write_text(text)


def check(proc, work, out, brief, interrupt):
    def wait(label, condition, timeout=5):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            frame=run.frame(proc, work)
            if condition(frame):
                run.save_png(frame,out/(label+'.png'))
                return frame
            time.sleep(.02)
        run.save_png(frame,out/(label+'-failed.png'))
        raise RuntimeError('Unexpected pixels '+label)

    def key(name, seconds=.38):
        run.press(proc,name,seconds)

    wait('start',lambda img:dashboard(img)=='classic',9)
    for theme in 'ACE':
        key('bracket_left',.64)
        start=wait(theme+'-reference',lambda img:dashboard(img)==theme)
        for i in range(0 if interrupt else 3):
            key('left',.14)
            damaged=wait(f'{theme}-damage{i}',lambda img:img!=start and dashboard(img)==theme,1.2)
            offset=3*([118,417,248][i]*720+[456,371,2][i])
            assert damaged[offset:offset+3]!=start[offset:offset+3]
            if i==2:
                time.sleep(1.2)
                result=wait(theme+'-combined',lambda img:dashboard(img)==theme and img not in (start,damaged))
                key('up')
                time.sleep(.36)
                require(result==run.frame(proc,work),theme+' clean frame after row damage + Av')
                for _ in range(3): key('bracket_right')
            wait(f'{theme}-restored{i}',lambda img:img==start)
        if not interrupt: print('PASS', theme, 'rectangle, isolated pixel, row plus simultaneous Av change',flush=True)
        if theme=='A':
            previous=start
            for stop in STOPS:
                key('p',.28)
                previous=wait(f'iris-{stop:03d}',lambda f:f!=previous and dashboard(f)=='A')
                if interrupt:
                    require(previous[3*(12*720+620):3*(12*720+636)]==start[3*(12*720+620):3*(12*720+636)],'expected interrupted copy and protected retry')
                key('up',.3)
                require(previous==run.frame(proc,work),f'Av {stop} incremental vs full')
            key('p')
            wait('iris-return',lambda img:img==start)
            print('PASS',len(STOPS),'aperture frames vs forced redraws',flush=True)
            if interrupt:
                print('PASS LCD epoch changed mid-commit, all retries stayed in the dashboard')
                return 0
    if not brief:
        # The next bracket_left after E selects A, just as from Classic.
        return old.check(proc,work,out,False,initial="E")
    return 0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--damage-only',action='store_true')
    parser.add_argument('--flip', action='store_true', help='Interrupt the narrow commit of every A aperture update')
    args=parser.parse_args()
    out=Path(tempfile.mkdtemp(prefix='s9-dashboard-',dir=run.PROJECT/'private/emulation'))
    print(out,flush=True)
    with tempfile.TemporaryDirectory(prefix='s9-dashboard-',dir=run.HOME) as folder:
        build=old.build_private(Path(folder),'s9',lambda p:instrument(p,args.flip))
        with patch.dict(run.BUILDS,{'s9':build}), patch.dict(os.environ,{'EOS_LOCAL_LOG':'0'}), \
             patch.object(sys,'argv',['run.py','--build','s9','--test']), \
             patch.object(run,'capture',lambda proc,work,_:check(proc,work,out,args.damage_only,args.flip)):
            return run.main()


if __name__=='__main__':
    sys.exit(main())
