from pathlib import Path
import sys
name=sys.argv.pop(1)
root=Path(__file__).resolve().parents[1]
p=root/{'boot':'remote/tests/boot.py','panel':'remote/test_camera.py','loop':'tests/qemu.py','photo':'tests/qemu.py'}[name]
s=p.read_text().replace('s30a','s30b').replace('S30.1','S30.2')
if name in ('photo','loop'):sys.argv.insert(1,'remote-'+name)
exec(compile(s,str(p),'exec'),{'__name__':'__main__','__file__':str(p)})
