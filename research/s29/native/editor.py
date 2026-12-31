#!/usr/bin/env python3
"""Navigate Canon's own playback menu on a disposable QEMU image. No code injection."""
from play import HERE,run,test
import argparse
def controls(label,keys):
    def action(proc,folder):
        for i,(key,delay) in enumerate(keys):
            run.press(proc,key,delay)
            shot=run.frame(proc,folder)
            if (label=='resize' and i==6) or (label=='filters' and i==5):
                y=425 if label=='resize' else 370
                pos=(y*720+700)*3
                if shot[pos+2]<145 or shot[pos+1]>140 or shot[pos]>80:
                    raise RuntimeError('Expected Canon playback menu row not selected')
            run.save_png(shot,HERE/f'{label}-{i+1:02d}-{key}.png')
    action.__name__=label
    return action

if __name__=='__main__':
    actions={
        'nav':[('m',.9)]+[('right',.45)]*5,
        'resize':[('m',.9)]+[('left',.38)]*5+[('down',.5),('spc',4),('spc',2),('spc',2)],
        'filters':[('m',.9)]+[('left',.38)]*5+[('spc',4),('spc',2),('spc',2)],
        'playmenu':[('m',.9)]+[('left',.38)]*5+[('up',.5)],
    }
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case',choices=actions)
    case=parser.parse_args().case
    test('jpeg','stock',controls(case,actions[case]))
