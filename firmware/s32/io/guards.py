#!/usr/bin/env python3
"""Reuse the S31 owner, display and interrupted-file regressions with S32 sources."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import test

spec=importlib.util.spec_from_file_location('s31guard',test.PREV/'guards.py')
guard=importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
guard.test=test.old
if __name__=='__main__':
    with TemporaryDirectory(prefix='s32-guard-') as d:
        root=Path(d)
        for file,txt in test.files().items(): (root/file).write_text(txt)
        guard.screen(root)
        guard.failures(root)
