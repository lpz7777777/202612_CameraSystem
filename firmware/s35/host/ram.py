from pathlib import Path
r=Path(__file__).resolve().parents[2]/'s30/remote/check/ram.py'
s=r.read_text().replace('"s30a"', '"s35"').replace('inspect("s30")', 'inspect("s34")').replace('"S30.1"', '"S35"')
s=s.replace("64*4 + 64*8}",'64*4 + 64*8 + (6144 if tag=="s35" else 4096)}').replace("TABLE=22704","TABLE=28848")
exec(compile(s,str(r),'exec'),dict(__name__='__main__',__file__=str(r)))
