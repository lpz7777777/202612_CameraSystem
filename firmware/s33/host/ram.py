from pathlib import Path
r=Path(__file__).resolve().parents[2]/'s30/remote/check/ram.py'
s=r.read_text().replace('"s30a"', '"s33"').replace('inspect("s30")', 'inspect("s32")').replace('"S30.1"', '"S33"')
exec(compile(s,str(r),'exec'),dict(__name__='__main__',__file__=str(r)))
