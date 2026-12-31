from pathlib import Path
r=Path(__file__).resolve().parents[2]/'s30/remote/check/ram.py'
s=r.read_text().replace('"s30a"', '"s34"').replace('inspect("s30")', 'inspect("s33")').replace('"S30.1"', '"S34"')
s=s.replace("64*4 + 64*8}",'64*4 + 64*8 + (4096 if tag=="s34" else 0)}').replace("TABLE=22704","TABLE=26800")
exec(compile(s,str(r),'exec'),dict(__name__='__main__',__file__=str(r)))
