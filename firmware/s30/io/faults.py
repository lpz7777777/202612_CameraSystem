#!/usr/bin/env python3
"""Re-run S28's generic S21 memory-file faults on the generated CR2 path."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
import shutil
import sys

import apply

if __name__=='__main__':
    with TemporaryDirectory(prefix='s30-cr-faults-') as tmp:
        d=Path(tmp)
        for name,value in apply.sources().items():
            (d/name).write_text(value)
        shutil.copy(apply.BASE/'cr2_layout.h',d)
        s28=apply.BASE.parents[1]
        code=(s28/'test_storage.py').read_text()
        code=apply.replace(code,'here = Path(__file__).resolve().parent','here = Path('+repr(str(s28))+')')
        code=apply.replace(code,"here/'src/storage'","Path("+repr(str(d))+")")
        code=apply.replace(code,"for stem in ('test_pending','test_preview_faults'):",
                          "for stem in ('test_preview_faults',):")
        checker=d/'generic.py'
        checker.write_text(code)
        run([sys.executable,'-B',checker],check=True)
