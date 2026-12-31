"""Archive only unreferenced top-level emulator captures, never mounted media."""
from pathlib import Path
import argparse,os,stat,re,hashlib,json,datetime
root=Path(__file__).resolve().parents[1]
base=root/'private/emulation'
def check(ok,where):
    if not ok:raise RuntimeError(where)
def real(p):
    s=p.lstat()
    check(not p.is_symlink() and not getattr(s,'st_file_attributes',0)&0x400 and
          (stat.S_ISREG(s.st_mode) or stat.S_ISDIR(s.st_mode)),p)
    return p.resolve()
def tree(p):
    check(real(p).is_relative_to(base),'external directory')
    result={'dirs':[],'files':[]}
    for x in sorted(p.rglob('*')):
        check(real(x).is_relative_to(p),x)
        rel=x.relative_to(p).as_posix()
        if x.is_dir(): result['dirs'].append(rel)
        else:
            with x.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
            result['files'].append(dict(path=rel,size=x.stat().st_size,sha256=h))
    return result
def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--apply',action='store_true')
    opts=arg.parse_args()
    check(real(base)==base and real(base/'archive')==base/'archive','root')
    cutoff=datetime.datetime(2026,12,22,2,55).timestamp()
    dirs={d.name:d for d in base.iterdir() if d.is_dir() and d.stat().st_mtime<cutoff and
          re.fullmatch(r'(s[0-9]+a?|700D|tmp10|film10|native10)-[\w.-]+',d.name)}
    check(len(dirs)>0,'empty')
    hits={k:[] for k in dirs}
    pattern=re.compile(b'|'.join(re.escape(k.encode()) for k in sorted(dirs,key=len,reverse=True)),re.I)
    scanned=0
    for path,children,files in os.walk(root,followlinks=False):
        top=Path(path)
        children[:]=[x for x in children if x not in {'.git','.deps','__pycache__','node_modules'} and
                      not (top==base and x in dirs) and not (top/x).is_symlink()]
        for name in files:
            p=top/name
            if p.suffix.casefold() not in ('.md','.py','.txt','.sh','.ps1','.json','.cmd','.js','.log','.html','.csv','.ini','.rst','.toml','.xml','.yml','.patch','.cfg','.c','.h','.inc','.tsv'):continue
            scanned+=1
            with p.open('rb') as f:
                left=b''
                while data:=f.read(1<<20):
                    chunk=left+data
                    for k in set(m.group().decode().lower() for m in pattern.finditer(chunk)):
                        for dk in dirs:
                            if k==dk.lower() and str(p.relative_to(root)) not in hits[dk]:hits[dk].append(str(p.relative_to(root)))
                    left=data[-256:]
    todo=[]
    for k,p in dirs.items():
        if hits[k]:continue
        dest=base/'archive'/k.split('-')[0].lower()/k
        check(real(p)==p and p.parent==base and dest.resolve().is_relative_to(base/'archive')
            and not dest.exists() and dest.resolve()==dest,k)
        if any(y.stat().st_mtime>=cutoff for y in p.rglob('*')):continue
        todo.append(dict(old=k,new=dest.relative_to(base).as_posix(),tree=tree(p)))
    out=dict(scanned=scanned,kept=[k for k in hits if hits[k]],moves=todo)
    print('scanned',scanned,'move',len(todo),'referenced',len(out['kept']),'files',sum(len(x['tree']['files']) for x in todo),flush=True)
    dst=base/'archive-s29a.json'
    if opts.apply and todo:
        with dst.open('x',encoding='utf8') as f:json.dump(out,f,indent=1)
        for item in todo:
            a=base/item['old'];b=base/item['new']
            b.parent.mkdir(exist_ok=True)
            check(real(b.parent)==b.parent and b.parent.parent==base/'archive' and not b.exists() and real(a)==a and a.parent==base and tree(a)==item['tree'],a)
            a.rename(b)
            check(tree(b)==item['tree'],b)
        print('PASS moved and verified',len(todo))
if __name__=='__main__':main()
