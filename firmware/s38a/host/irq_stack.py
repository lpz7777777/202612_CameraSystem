"""Run the pinned S37.1 ARM fixture on S38.1. Same 14,592-byte wire/storage union."""
from pathlib import Path
src=Path(__file__).resolve().parents[2]/'s37a/host/irq_stack.py'
fixture=src.read_text()
assert fixture.count("check('s37a',source)")==1
fixture=fixture.replace("check('s37a',source)", "check('s38a',source)").replace('S37.1','S38.1')
exec(compile(fixture,str(src),'exec'),globals())
