from pathlib import Path
old=Path(__file__).resolve().parents[2]/'s38/host/linked.py'
exec(compile(old.read_text(),str(old),'exec'),dict(paired=True))
