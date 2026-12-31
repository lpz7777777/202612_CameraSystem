"""Detect Thumb-1 BL that would enter an external ARM-only DryOS stub in Thumb state."""
import re,subprocess,sys
from pathlib import Path
def inspect(p):
    stubs={int(a,16):n for a,n in re.findall(r'^([\da-f]+) [Aa] (\S+)$',subprocess.check_output(['arm-none-eabi-nm',p],text=True),re.M)}
    fn=''
    issues=[]
    count=0
    for l in subprocess.check_output(['arm-none-eabi-objdump','-d',p],text=True).splitlines():
        m=re.search(r'^\w+ <(.+)>:',l)
        if m:fn=m[1]
        match=re.match(r'\s*([a-f\d]+):\s+f[0-7][a-f\d]{2}\s+f[8-f][a-f\d]{2}\s+bl\s+([a-f\d]+)',l)
        if match:
            count+=1
            addr=int(match[2],16)
            if addr in stubs:issues.append((fn,match[1],hex(addr),stubs[addr]))
    if count<1000:raise RuntimeError("unexpected disassembler output or incomplete ELF")
    return issues
if __name__=='__main__':
    for name in sys.argv[1:] or ['s32','s33']:
        tree=Path((Path.home()/'ml700d-work'/f'{name}.path').read_text().strip()) if '/' not in name else Path(name)
        issues=inspect(tree/'platform/700D.115/build/magiclantern')
        print(name,len(issues))
        for i in issues:print(*i)
        if issues and name!='s32':raise SystemExit(1)
