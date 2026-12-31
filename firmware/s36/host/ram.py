"""S35.1 -> S36, additional bounded 1 KiB, with the final linked ARM images."""
from pathlib import Path

path = Path(__file__).resolve().parents[2] / 's30/remote/check/ram.py'
code = path.read_text().replace('"s30a"', '"s36"').replace('inspect("s30")', 'inspect("s35a")')
code = code.replace('"S30.1"', '"S36"').replace('64*4 + 64*8}', '64*4 + 64*8 + (7168 if tag=="s36" else 6144)}')
assert code.count('TABLE=22704') == 1
exec(compile(code.replace('TABLE=22704','TABLE=29872'), str(path), 'exec'),
     dict(__name__='__main__', __file__=str(path)))
