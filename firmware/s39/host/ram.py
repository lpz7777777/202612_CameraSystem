"""S38.1 -> S39, with the final linked ARM images."""
from pathlib import Path

path = Path(__file__).resolve().parents[2] / 's30/remote/check/ram.py'
code = path.read_text().replace('"s30a"', '"s39"').replace('inspect("s30")', 'inspect("s38a")')
code = code.replace('"S30.1"', '"S39"').replace('64*4 + 64*8}', '64*4 + 64*8 + 14592}')
assert code.count('TABLE=22704') == 1
exec(compile(code.replace('TABLE=22704','TABLE=37296'), str(path), 'exec'),
     dict(__name__='__main__', __file__=str(path)))
