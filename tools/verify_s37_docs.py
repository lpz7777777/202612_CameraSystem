"""Validate navigation without following external URLs or opening photographs."""
import subprocess,json,re
from pathlib import Path
from urllib.parse import unquote
root=Path(__file__).resolve().parents[1]
paths=[root/p for p in ('README.md','index.html','private/README.md','private/organization/README.md',
    'firmware/README.md','build/README.md','tools/README.md','emulation/README.md','research/README.md',
    'private/studio-link/README.md','studio-link/README.md','private/organization/history/README.md',
    'docs/studio-next.md','docs/versions.md','docs/README.md','docs/studio-s35.md','docs/studio-s36.md','docs/studio-s37.md','private/organization/s36-tests/field.html')]
for folder in ('firmware/s37a','private/organization/s37a-tests','firmware/s37','research/s37','private/organization/s37-tests','firmware/s36','firmware/s36a','research/s36','private/organization/s36-tests','private/organization/s36a-tests','firmware/s35','firmware/s35a','research/s35','private/organization/s35-tests','private/organization/s35a-tests'):
 paths.extend((root/folder).rglob('*.md'))
for folder in ('firmware/s13','firmware/s14','firmware/s15','firmware/s15a','firmware/s16'):
 paths.append(root/folder/'README.md')
paths.extend(root/f'docs/history/S{n}.md' for n in (11,13,14))
count=0
errors=[]
for f in paths:
 if not f.is_file():errors.append(str(f));continue
 for md,html in re.findall(r'\]\(([^)]+)\)|(?:href|src)="([^"]+)"',f.read_text('utf-8-sig')):
  target=unquote((md or html).split('#')[0])
  if not target or '://' in target or target.startswith(('data:','mailto:')):continue
  count+=1
  if not (f.parent/target).exists():errors.append(f'{f.name} -> {target}')
items=json.loads((root/'docs/catalog.js').read_text().removeprefix('const items=').strip()[:-1])
for group,name,path in items:
 if path.lower().endswith(('.jpg','.jpeg','.cr2','.bin','.png')) or not (root/path).exists():errors.append(path)
if errors: raise SystemExit('\n'.join(errors))
print('PASS',len(paths),'documents,',count,'local links and',len(items),'catalog entries')
