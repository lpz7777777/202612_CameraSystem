"""Build the offline project finder and list the local emulator runs separately."""
from pathlib import Path
import json,re,subprocess,sys
from collections import defaultdict
from urllib.parse import quote
root=Path(__file__).resolve().parents[1]
# The shared index must be identical on a development machine and a clean clone.
# Use --local for a separate, ignored index of local artifacts and prior runs.
LOCAL = '--local' in sys.argv
def tracked():
    if LOCAL: return None
    data=subprocess.check_output(['git','-C',str(root),'ls-files','-z'])
    return set(data.decode('utf8').rstrip('\0').split('\0'))
tracked_files=tracked()
def included(p):
    name=p.relative_to(root).as_posix()
    if LOCAL: return True
    if p.is_dir():return any(f.startswith(name+'/') for f in tracked_files)
    return name in tracked_files
def key(s):
    return [int(x) if x.isdigit() else x for x in re.split(r'([0-9]+)',s.lower())]
def catalog():
    # Never enumerate personal pictures, backup contents, binary dumps, SD or local test images.
    entries=[]
    if not LOCAL:
        groups={'firmware':'固件','research':'研究','emulation':'仿真','docs':'说明','scripts':'工具',
                'design':'设计','previews':'设计','studio-link':'联机','tools':'工具'}
        for name in sorted(tracked_files,key=lambda s:(key(s),s)):
            path=root/name
            if path.suffix.lower() not in ('.md','.sh','.py','.cmd','.lua','.inc','.c','.h','.html','.ps1','.sha256','.js','.cjs','.patch','.s','.ld'):
                continue
            if name in ('docs/catalog.js','index.html'):continue
            category=groups.get(name.split('/')[0],'说明')
            label=path.name
            if path.suffix=='.md':
                label=next((s[2:].strip() for s in path.read_text(encoding='utf-8-sig').splitlines() if s.startswith('# ')),label)
            elif label in ('index.html','release.sha256'):
                label=path.parent.name+' / '+label
            entries.append([category,label,name])
        (root/'docs/catalog.js').write_bytes(('const items='+json.dumps(entries,ensure_ascii=False,separators=(',',':'))+';\n').encode())
        print(len(entries),'source links')
        return
    for cat,paths in [
        ('说明',['README.md','docs/**/*.md']),
        ('联机',['studio-link/*.py','studio-link/*.cmd','studio-link/**/README.md','firmware/link/**/*.py','firmware/link/**/*.inc','firmware/link/files.json']),
        ('固件',['firmware/**/README.md','firmware/s37a/**/*.py','firmware/s37/**/*.py','firmware/s36a/**/*.py','firmware/s36a/**/*.inc','firmware/s36/**/*.py','firmware/s36/**/*.inc','firmware/s36/**/*.sh','firmware/s35a/**/*.py','firmware/s35a/**/*.inc','firmware/s35/**/*.py','firmware/s35/**/*.inc','firmware/s35/**/*.[ch]','firmware/s35/**/*.sh',
                'firmware/s34/**/*.py','firmware/s34/**/*.inc','firmware/s34/**/*.h','firmware/s34/**/*.sh',
                'firmware/s33/**/*.py','firmware/s33/**/*.inc','firmware/s33/**/*.sh',
                'firmware/s32/**/*.py','firmware/s32/**/*.inc','firmware/s32/**/*.sh',
                'firmware/s31/**/*.py','firmware/s31/**/*.inc','firmware/s30/**/*.py','firmware/s30/**/*.inc','firmware/s30/*/release.sha256','firmware/*/release.sha256','firmware/s29a/**/*.inc',
                'firmware/s29a/**/*.py','firmware/s29a/jpwatch/*.[ch]','build/README.md','build/700D.115-*']),
        ('工具',['tools/*.py','tools/*.sh','tools/**/README.md','scripts/README.md','scripts/examples/*.LUA','vendor/README.md']),
        ('仿真',['emulation/*.py','emulation/*.cmd','emulation/versions/*.cmd','emulation/**/README.md']),
        ('设计',['previews/**/index.html','previews/**/README.md','previews/s8/posters.html','design/**/index.html','design/**/README.md']),
        ('研究',['research/**/*.md','research/s37/**/*.py','research/s37/**/*.[ch]','research/s36/**/*.py','research/s36/**/*.[ch]','research/s35/**/*.py','research/s35/**/*.[ch]','research/s34/**/*.py','research/s34/**/*.[ch]','research/s33/**/*.py','research/s32/**/*.py']),
        ('本机记录',['private/organization/history/README.md','private/organization/link-tests/README.md','private/organization/storage-cleanup/README.md','private/studio-link/README.md','private/README.md','private/organization/README.md','private/organization/s*/README.md','private/emulation/README.md','private/emulation/runs.md'])]:
        group=set()
        for pattern in paths:group.update(root.glob(pattern))
        for path in sorted(group,key=lambda p:key(p.as_posix())):
            href=path.relative_to(root).as_posix()
            if '/project/work/' in href or '/node_modules/' in href:continue
            if path.is_dir(): href+='/'
            label=path.name
            if path.suffix=='.md':
                label=next((s[2:].strip() for s in path.read_text(encoding='utf-8-sig').splitlines() if s.startswith('# ')),label)
            elif path.name in ('index.html','README.md','release.sha256'):label=path.parent.name+' / '+label
            entries.append([cat,label,href])
    (root/'docs/catalog.local.js').write_text('const localItems='+json.dumps(entries,ensure_ascii=False,indent=None).replace('</','<\\/')+';\n',encoding='utf8')
    print(len(entries),'finder links')
def runs():
    base=root/'private/emulation'
    if not base.is_dir():return
    groups=defaultdict(list)
    for d in base.iterdir():
        if not d.is_dir() or d.name in ('archive','runs'):continue
        groups[d.name.split('-')[0]].append(d)
    lines=['# 仿真资料索引','','[当前版本输出](runs/) · [历史归档](archive/README.md) · [返回说明](README.md)','',
           '以下为仍在原位的旧目录。版本前缀由测试脚本指定，实际运行版本以当时的日志为准。','']
    for label in sorted(groups,key=key,reverse=True):
        lines+=['<details>',f'<summary>{label} · {len(groups[label])} 个目录</summary>','']
        for d in sorted(groups[label],key=lambda p:key(p.name)):
            lines.append(f'- [{d.name}]({quote(d.name)}/)')
        lines+=['','</details>','']
    (base/'runs.md').write_text('\n'.join(lines),encoding='utf8')
    print(sum(map(len,groups.values())),'emulator runs')
def versions():
    lines=['# EOS 700D 版本目录','','[工程首页](../index.html) · [说明](README.md) · [开发路线](studio-next.md) · [构建](BUILD.md)','',
        '同一行对应同一版本。测试使用本机材料。表中空位表示未发现独立入口，早期实现见 [固件说明](../firmware/README.md) 和 [历代说明](history/README.md)。','',
        '| 版本 | 使用说明 | 源码与工具 | 构建 | 验证 |','|---|---|---|---|---|']
    def cell(options):
        links=[]
        for title,name in options:
            p=root/name
            if not p.exists() or not included(p):continue
            if p.is_dir() and (p/'README.md').exists():p=p/'README.md'
            path=p.relative_to(root).as_posix()
            links.append('['+title+'](../'+path+('/' if p.is_dir() else '')+')')
        return ' · '.join(links) or '—'
    for version,tag,base in [('S39','s39','s39'),('S38.1','s38a','s38'),('S38','s38','s38')]:
        cols=[version,cell([('操作与验证',f'docs/studio-{base}.md'),('硬件研究',f'research/{base}')]),
              cell([('机身',f'firmware/{tag}'),('试验',f'firmware/{tag}/trial.inc')]),
              cell([('输出',f'build/700D.115-{tag}'),('清单',f'firmware/{tag}/release.sha256'),('升级',f'firmware/{tag}/transition.py')]),
              cell([('记录',f'private/organization/{tag}-tests'),('整机回归',f'firmware/{tag}/tests/suite.py')])]
        lines.append('| '+' | '.join(cols)+' |')
    lines+=['| S37.1 | '+cell([('操作与验证','docs/studio-s37.md'),('硬件研究','research/s37')])+
            ' | '+cell([('机身','firmware/s37a'),('CR2 低内存','firmware/s37a/io')])+
            ' | '+cell([('输出','build/700D.115-s37a'),('校验','firmware/s37a/release.sha256'),('升级计划','firmware/s37a/transition.py')])+
            ' | '+cell([('记录','private/organization/s37a-tests'),('整机回归','firmware/s37a/tests/suite.py')])+' |']
    lines+=['| S37 | '+cell([('操作与验证','docs/studio-s37.md'),('硬件研究','research/s37')])+
            ' | '+cell([('机身','firmware/s37'),('CR2 读写','firmware/s37/io')])+
            ' | '+cell([('输出','build/700D.115-s37'),('校验','firmware/s37/release.sha256'),('升级计划','firmware/s37/transition.py')])+
            ' | '+cell([('记录','private/organization/s37-tests'),('整机回归','firmware/s37/tests/suite.py')])+' |']
    for label,tag in [('S36.1','s36a'),('S36','s36')]:
        lines+=['| '+label+' | '+cell([('操作与验证','docs/studio-s36.md'),('硬件研究','research/s36')])+
            ' | '+cell([('机身','firmware/'+tag),('调色','firmware/s36/accel')])+
            ' | '+cell([('输出','build/700D.115-'+tag),('校验','firmware/'+tag+'/release.sha256'),('升级计划','firmware/'+tag+'/transition.py')])+
            ' | '+cell([('记录','private/organization/'+tag+'-tests'),('整机回归','firmware/'+tag+'/tests/suite.py')])+' |']
    lines+=['| S35.1 | '+cell([('操作与验证','docs/studio-s35.md'),('硬件研究','research/s35')])+
            ' | '+cell([('机身','firmware/s35a'),('两半幅取样','firmware/s35a/window.inc')])+
            ' | '+cell([('输出','build/700D.115-s35a'),('校验','firmware/s35a/release.sha256'),('升级计划','firmware/s35a/transition.py')])+
            ' | '+cell([('记录','private/organization/s35a-tests'),('整机回归','firmware/s35a/tests/suite.py')])+' |',
            '| S35 | '+cell([('操作与验证','docs/studio-s35.md'),('硬件研究','research/s35')])+
            ' | '+cell([('机身','firmware/s35'),('文件缓存','firmware/s35/cache/cache_counts.inc'),('通道观察','firmware/s35/probe/watch.inc')])+
            ' | '+cell([('输出','build/700D.115-s35'),('校验','firmware/s35/release.sha256'),('升级计划','firmware/s35/transition.py')])+
            ' | '+cell([('记录','private/organization/s35-tests'),('整机回归','firmware/s35/tests/suite.py'),('缓存回归','research/s35/cache/check.py')])+' |',
            '| S34 | '+cell([('操作与验证','docs/studio-s34.md'),('硬件研究','research/s34')])+
            ' | '+cell([('机身','firmware/s34'),('小堆分类','firmware/s34/heap/heap_owned.inc'),('通道观察','firmware/s34/probe/watch.inc')])+
            ' | '+cell([('输出','build/700D.115-s34'),('校验','firmware/s34/release.sha256'),('升级计划','firmware/s34/transition.py')])+
            ' | '+cell([('记录','private/organization/s34-tests'),('整机回归','firmware/s34/tests/suite.py'),('内存回归','firmware/s34/heap/test_arm.py')])+' |',
            '| S33 | '+cell([('操作与验证','docs/studio-s33.md'),('硬件研究','research/s33')])+
            ' | '+cell([('机身','firmware/s33'),('小堆','firmware/s33/heap'),('硬件观察','firmware/s33/probe/watch.inc')])+
            ' | '+cell([('输出','build/700D.115-s33'),('校验','firmware/s33/release.sha256'),('升级计划','firmware/s33/transition.py')])+
            ' | '+cell([('记录','private/organization/s33-tests'),('整机回归','firmware/s33/tests/suite.py'),('内存回归','firmware/s33/heap/test_arm.py')])+' |',
            '| S32 | '+cell([('操作与验证','docs/studio-s32.md'),('硬件研究','research/s32')])+
            ' | '+cell([('机身','firmware/s32'),('CR2','firmware/s32/io'),('观察','firmware/s32/probe/watch.inc')])+
            ' | '+cell([('输出','build/700D.115-s32'),('校验','firmware/s32/release.sha256'),('升级计划','firmware/s32/transition.py')])+
            ' | '+cell([('记录','private/organization/s32-tests'),('整机回归','firmware/s32/tests/suite.py')])+' |',
            '| S31 | [USB 试拍与实机验证](studio-s31.md) | '+cell([('机身','firmware/s31'),('长期许可','firmware/s31/capture.inc'),('构建','tools/build.sh')])+' | [输出](../build/700D.115-s31/) · [校验](../firmware/s31/release.sha256) | [离线测试](../private/organization/s31-tests/desktop.log) · [整机回归](../firmware/s31/tests/README.md) |',
            '| S30.2 | [重启后复核与联机调试](studio-s30.md) | [机身](../firmware/s30/README.md) · [暂存诊断](../firmware/s30/recover/apply.py) · [构建](../tools/build_link.sh) | [输出](../build/700D.115-s30b/) · [校验](../firmware/s30/recover/release.sha256) | '+cell([('仿真、联机与实拍 3199','private/organization/s30b-tests')])+' |',
            '| S30.1 | [画面调试](studio-s30.md) | [机身](../firmware/s30/README.md) · [电脑端](../studio-link/remote.py) | [输出](../build/700D.115-s30a/) · [校验](../firmware/s30/remote/release.sha256) | [仿真和暂存，未实机安装](../private/organization/s30a-tests/README.md) |',
            '| S30 | [长期联机](studio-s30.md) | [内核与测试](../firmware/s30/README.md) · [加速研究](../research/s30/README.md) | [输出](../build/700D.115-s30/) · [校验](../firmware/s30/release.sha256) | [实机与仿真](../private/organization/s30-tests/README.md) |']
    lines+=['| S29.2 | [USB 联机](studio-s29b.md) | [核心](../firmware/link/README.md) · [编译](../tools/build_link.sh) · [电脑端](../studio-link/README.md) | [输出](../build/700D.115-s29b/) · [校验](../firmware/link/release.sha256) | [联调](../private/organization/link-tests/README.md) · [实拍](../private/organization/s29b-field/README.md) |']
    for v in ['s29a']+[f's{i}' for i in range(29,15,-1)]+['s15a']+[f's{i}' for i in range(15,2,-1)]+['studio','zh']:
        title={'s29a':'S29.1','s15a':'S15a','studio':'S2','zh':'ZH1'}.get(v,v.upper())
        n={'studio':'s2','zh':'zh1'}.get(v,v)
        cells=[title,cell([('操作',f'docs/studio-{v}.md'),('胶片',f'docs/film-{v}.md'),('历史',f'docs/history/{title}.md'),('预览',f'previews/{n}')]),
        cell([('固件','firmware/'+v),('编译','tools/build_'+v+'.sh'),('增量','tools/apply_'+v+'.py'),('研究','research/'+v)]),
        cell([('输出','build/700D.115-'+v),('校验','firmware/'+v+'/release.sha256')]),
        cell([('测试','private/organization/'+v+'-tests'),('实机','private/organization/'+v+'-field'),('复核','private/organization/'+v+'-inspect')])]
        lines.append('| '+' | '.join(cells)+' |')
    if not LOCAL:
        # Early version rows predate cell() and have hard-coded artifact links.
        lines=[re.sub(r'\[[^]]+\]\(\.\./(?:private/|build/700D)[^)]*\)','本机留存',line) for line in lines]
        lines=[line.replace('本机留存 · ', '').replace(' · 本机留存','') for line in lines]
    (root/('docs/versions.local.md' if LOCAL else 'docs/versions.md')).write_text('\n'.join(lines)+'\n',encoding='utf8')
if __name__=='__main__':
    versions()
    if LOCAL:runs()
    catalog()
