"""Reuse S30.1 RAM and remote fixtures against S30.2 generated sources."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1] / "remote/check"


def inherited(file, edits):
    source = TESTS / file
    data = source.read_text()
    for old,new in edits:
        if old not in data:
            raise ValueError(old)
        data = data.replace(old,new)
    exec(compile(data,str(source),"exec"),dict(__name__="__main__", __file__=str(source),
                                              CASE_DIR=HERE))


if __name__ == "__main__":
    inherited("ram.py", [
        ('"s30a"', '"s30b"'),
        ('inspect("s30")', 'inspect("s30a")'),
        ('"S30.1"', '"S30.2"'),
    ])
    tree = Path((Path.home() / "ml700d-work/s30b.path").read_text().strip())
    io = (tree / "src/studio_update.inc").read_text()
    assert set(re.findall(r"sl_fault\s*=\s*(\d+);",io)) == set("012345678")
    inherited("run.py", [
        ("s30a.path","s30b.path"),
        ('"S30.1"', '"S30.2"'),
        ("TemporaryDirectory(dir=HERE)", "TemporaryDirectory(dir=CASE_DIR)"),
        ("len(fields)==32", 'len(fields)==33 and "io" in fields'),
        ("1 if k in boolean else", '1 if k in boolean or k=="io" else'),
        ('fixture += \'\\n#include "exercise.c"', 'fixture = "static unsigned sl_fault=8;\\n"+fixture\n    fixture += \'\\n#include "exercise.c"'),
        ('assert sample["write"]', 'assert sample["io"] == 8 and sample["write"]'),
    ])
