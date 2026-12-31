"""Treat an already developed Velvia JPEG as a synthetic input, in memory only."""
from pathlib import Path
import sys, hashlib
root=Path(__file__).resolve().parents[3]
p=root/'firmware/s28/accel/films.py'
namespace={'__file__':str(p),'__name__':'__main__'}
exec(compile(p.read_text().split('try:\n    import PIL')[0],str(p),'exec'),namespace)
data=(root/'private/organization/s30b-tests/live/3199/IMG_3199.JPG').read_bytes()
assert hashlib.sha256(data).hexdigest()=='37e386ef6e00070c2b3faf957c5a9d9e280ea1bd3fa3208d72952bdfd1a4e68f'
outputs=[]
for key in ('orig','s28'):
    camera=namespace['Pipeline'](Path(sys.argv[1]),key)
    camera.film=8
    out=camera.run(data,256*1024)
    assert out
    outputs.append((out,camera.used))
assert outputs[0]==outputs[1]
print('PASS synthetic regrade Velvia 3199, 5184x3456, matching ARM output and workspace',len(out),camera.used,hashlib.sha256(out).hexdigest())
