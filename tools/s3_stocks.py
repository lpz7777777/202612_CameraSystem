"""Generate film menu definitions. Use --check before every firmware build."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]/'firmware/s3'
stocks = json.loads((root/'stocks.json').read_text(encoding="utf8"))
assert [s['id'] for s in stocks]==list(range(1,11))
assert len({s['name'] for s in stocks})==len(stocks)
assert len({(s['style'],s['ba'],s['gm']) for s in stocks})==len(stocks)
for s in stocks:
    assert 2<=s['style']<=7 and -9<=s['ba']<=9 and -9<=s['gm']<=9
    assert len(s['name'])<=24 and len(s['hint'])<60
    assert all('|' not in s[k] and '\n' not in s[k] for k in ('name','hint','zh'))

def sync(name,data):
    path=root/name
    if '--check' in sys.argv:
        if path.read_text(encoding='utf8').strip()!=data.strip():
            sys.exit(f"Re-run python tools/s3_stocks.py, stale {path}")
    else:
        path.write_text(data+'\n',encoding='utf8')

rows=[f'    X({s["id"]}, {json.dumps(s["name"])}, {s["style"]}, {s["ba"]}, {s["gm"]}, {json.dumps(s["hint"])})' for s in stocks]
sync('src/film_stock.inc','/* Generated from stocks.json. No camera ISO changes. */\n#define STUDIO_FILM_LIST(X) \\\n' + ' \\\n'.join(rows))
sync('stock-labels.txt','\n'.join(s['hint']+'|'+s['zh'] for s in stocks))
