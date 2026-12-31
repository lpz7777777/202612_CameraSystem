"""Run the S35 whole-frame comparison with the actual S36 module and LUTs."""
from pathlib import Path
p=Path(__file__).resolve().parents[2]/'s35/bridge/same.py'
code=p.read_text()
for a,b in [('700D.115-s35','700D.115-s36'),('firmware/s35/release','firmware/s36/release')]:
    assert code.count(a)==1
    code=code.replace(a,b)
exec(compile(code,str(p),'exec'),dict(__file__=str(p),__name__='__main__'))
