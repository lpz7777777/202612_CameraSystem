#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit S28 table migration on a disposable SD image; never reads any live card."""
from contextlib import contextmanager
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

project=Path(__file__).resolve().parents[3]
work=Path.home()/'ml700d-work'
sys.path.insert(0,str(project/'emulation'))
sys.path.append(str(work/'env/usr/lib/python3/dist-packages'))
from elftools.elf.elffile import ELFFile
from s4_reboot import virtual_body
from s10_write_test import observe
from studio_check import require
from s8_detect import dashboard
import run

def symbols(build):
    fields={'heap_size':(0x4b910,4),'heap_used':(0x4b924,4),'heap_peak':(0x4b920,4)}
    with (build/'magiclantern').open('rb') as f:
        syms=ELFFile(f).get_section_by_name('.symtab')
        names=('ml_reserved_mem magic_off ml_started studio_tables memcheck_entries history '
               'check_count history_mask actual_num_handlers actual_num_properties last_error '
               'studio_rt_denied studio_rt_spare_bytes history_index studio_rt_live_bytes studio_rt_blocks')
        for name in names.split():
            match=[s for s in syms.get_symbol_by_name(name) if s['st_size']==4]
            require(len(match)==1,name)
            fields[name]=(match[0]['st_value'],4)
    return fields

def boot_test(payload,fields,out):
    with virtual_body(payload) as disk:
        for k in range(2):
            with observe(disk,out,fields,'boot%d'%k) as (key,snap,read):
                first=None
                for name in ('home','menu','return'):
                    if name=='menu':key('delete',1.6)
                    if name=='return':key('delete',1.6)
                    pic=snap(name)
                    values=read(*fields)
                    print(k,name,values,'headroom',values['heap_size']-values['heap_peak'],flush=True)
                    v=values['studio_tables']
                    require(values['magic_off']==0 and values['ml_started']==1,'unexpected bypass')
                    require(v and v%4==0 and v==values['memcheck_entries'],'record table')
                    require(values['history']==v+4096 and values['history_mask']==1023 and values['check_count']==256,'history')
                    require(values['history_index']<1024 and not values['last_error'],'memcheck error')
                    require(0<values['actual_num_properties']<=values['actual_num_handlers']<=256,'property subscribers')
                    require(not values['studio_rt_spare_bytes'],'capture memory not idle')
                    if not first:first=v
                    require(v==first,'moved backing store')
                    require(values['heap_size']-values['heap_peak']>=24576,'less than 24 KiB at startup')
                    if name in ('home','return'):require(bool(dashboard(pic)),'missing Studio home')
                    if name=='menu':require(not dashboard(pic),'stuck on Studio home')
    print('PASS 2 successful starts, table addresses, capacities, subscriptions, retained small heap and memcheck')

def failure_test(payload,fields,out):
    with virtual_body(payload) as disk:
        args=[run.STUDIO_QEMU,'-M','700D,firmware=boot=1','-drive','if=sd,file=sd.img,format=raw',
              '-drive','if=ide,file=cf.img,format=raw,snapshot=on','-serial','null','-nic','none',
              '-monitor','stdio','-display','none']
        with tempfile.TemporaryFile() as log,subprocess.Popen(args,cwd=disk,stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,stderr=log) as proc:
            try:
                run.start_camera(proc,disk,log,False)
                time.sleep(2)
                for name,(address,n) in fields.items():
                    run.send(proc,f'pmemsave 0x{address:x} {n} {name}.raw')
                pic=run.frame(proc,disk)
                run.save_png(pic,out/'fallback.png')
                v={n:int.from_bytes((disk/(n+'.raw')).read_bytes(),'little') for n in fields}
                print(v,flush=True)
                require(not dashboard(pic) and v['magic_off']==1 and not v['ml_started'],'not bypassed')
                require(not v['studio_tables'] and not v['actual_num_handlers'] and not v['last_error'],'partial registration')
                require(v['check_count']==16 and v['history_mask']==63,'bootstrap capacity')
                run.press(proc,'f10',.4)
                require(proc.wait(timeout=12)==0,'guest did not shut down')
            finally:
                if proc.poll() is None:proc.kill()
    print('PASS denied table allocation, no Studio callbacks, Canon stills and normal shutdown')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',type=Path)
    p.add_argument('--base',choices=['s26','s27','s28'],default='s28')
    p.add_argument('--deny',action='store_true')
    args=p.parse_args()
    tree=args.tree or Path((work/'s28.path').read_text().strip())
    libs=run.HOME/'local/usr/lib/x86_64-linux-gnu'
    os.environ.update(LD_LIBRARY_PATH=f'{libs}:{libs}/pulseaudio',QEMU_AUDIO_DRV='none',SDL_AUDIODRIVER='dummy')
    out=project/'private/organization/s28-tests/ram'/('isolate' if args.tree else 'release')
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='ramcheck-',dir=work) as tmp:
        if args.deny:
            temp=Path(tmp)/'fault'
            shutil.copytree(tree,temp)
            tree=temp
            inc=tree/'src/studio_ram.inc'
            old='__mem_malloc(sizeof(*p),MEM_LAB_PIN,__FILE__,__LINE__);'
            raw=inc.read_text()
            require(raw.count(old)==1,'unexpected startup')
            # Retain both outcomes in the binary to keep symbol inspection valid.
            inc.write_text(raw.replace(old,'(mem_sem ? NULL : '+old[:-1]+');'))
            gcc=Path(shutil.which('arm-none-eabi-gcc')).parent
            with (out/'fault-build.log').open('w') as dest:
                subprocess.run(['make','-j4','CONFIG_QEMU=n','VERSION=700D.115-RAMTEST',f'ARM_BINPATH={gcc}'],
                               cwd=tree/'platform/700D.115',stdout=dest,stderr=subprocess.STDOUT,check=True)
        build=tree/'platform/700D.115/build'
        payload=Path(tmp)/'card'
        shutil.copytree(project/('build/700D.115-'+args.base),payload)
        if not args.deny and not args.tree:
            require((payload/'autoexec.bin').read_bytes()==(build/'autoexec.bin').read_bytes(),'release mismatch')
        shutil.copyfile(build/'autoexec.bin',payload/'autoexec.bin')
        shutil.copyfile(build/'700D_115.sym',payload/'ML/modules/700D_115.sym')
        fields=symbols(build)
        print('only copied temporary payload',tree,'deny',args.deny,flush=True)
        (failure_test if args.deny else boot_test)(payload,fields,out)

if __name__=='__main__':
    main()
