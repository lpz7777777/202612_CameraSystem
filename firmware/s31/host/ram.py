from pathlib import Path
r=Path(__file__).resolve().parents[2]/'s30/remote/check/ram.py'
s=r.read_text().replace('"s30a"', '"s31"').replace('inspect("s30")', 'inspect("s30b")').replace('"S30.1"', '"S31"')
exec(compile(s,str(r),'exec'),dict(__name__='__main__',__file__=str(r)))
