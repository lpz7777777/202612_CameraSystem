# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the address-independent completion handlers in the private test folder."""
from functools import lru_cache
from pathlib import Path
import os
import subprocess

CODE = 0xa1000
DATA = 0xa0800
HERE = Path(__file__).resolve().parent
WORK = HERE.parents[2]/'private/organization/s38-tests/encode'


@lru_cache(maxsize=1)
def compile_handlers():
    WORK.mkdir(parents=True,exist_ok=True)

    def run(*args):
        return subprocess.run(args,check=True,capture_output=True,
                              cwd=WORK,env=dict(os.environ,TMPDIR=str(WORK))).stdout

    run('arm-none-eabi-gcc','-mcpu=arm946e-s','-marm','-mfloat-abi=soft','-O2',
        '-nostdlib','-fno-stack-protector','-fno-unwind-tables','-fno-common',
        '-ffreestanding','-Wall','-Wextra','-Werror','-c',str(HERE/'private.c'),
        '-o','ticket.o')
    assert not run('arm-none-eabi-nm','-u','ticket.o')
    run('arm-none-eabi-objcopy','-O','binary','-j','.text','ticket.o','ticket.bin')
    code = (WORK/'ticket.bin').read_bytes()
    assert 0 < len(code) <= 4096
    symbols = {}
    for line in run('arm-none-eabi-nm','ticket.o').decode().splitlines():
        offset, section, name = line.split()
        if section == 'T':
            assert int(offset,16) < len(code)
            symbols[name] = CODE+int(offset,16)
    return code,symbols
