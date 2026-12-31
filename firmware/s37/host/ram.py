"""S36.1 -> S37, with the final linked ARM images."""
from pathlib import Path

path = Path(__file__).resolve().parents[2] / 's30/remote/check/ram.py'
code = path.read_text().replace('"s30a"', '"s37"').replace('inspect("s30")', 'inspect("s36a")')
code = code.replace('"S30.1"', '"S37"').replace('64*4 + 64*8}', '64*4 + 64*8 + (13568 if tag=="s37" else 7168)}')
assert code.count('TABLE=22704') == 1
exec(compile(code.replace('TABLE=22704','TABLE=36272'), str(path), 'exec'),
     dict(__name__='__main__', __file__=str(path)))
