"""Build an isolated virtual camera around the generated S30.1 USB includes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
TREE = Path((Path.home() / "ml700d-work/s30a.path").read_text().strip())
SRC = TREE / "src"
ELF = TREE / "platform/700D.115/build/magiclantern"
BASE = HERE.parents[2] / "link/ptp/check.c"


def compile_fixture():
    fixture = BASE.read_text().split('int main(void)')[0]
    fixture = fixture.replace("static unsigned cli(void) {assert(!critical);",
                              "static void interrupt_point(void);\n"
                              "static unsigned cli(void) {assert(!critical);interrupt_point();")
    fixture = fixture.replace('struct {unsigned job_state;}', 'struct {unsigned job_state; int raw_shutter;}')
    fixture = fixture.replace('#include "studio_link.inc"', (HERE / 'mocks.h').read_text())
    fixture += '\n#include "exercise.c"\n'
    for f in ["worker.inc", "console.inc", "surface.inc", "screen/panel.inc"]:
        assert (HERE.parent / f).read_text() == (SRC / ("rs_" + Path(f).name)).read_text(), f
    return fixture


def main():
    assert __debug__
    print("ELF sha256",hashlib.sha256(ELF.read_bytes()).hexdigest(),flush=True)
    # 32 integer fields, seven boolean conversions including persistent.
    # All others conservatively allowed eleven characters including a minus.
    import ast
    tail = (SRC / "studio_link.inc").read_text().split("return snprintf(buf,SL_JSON,")[-1]
    fmt = "".join(ast.literal_eval(s.strip()) for s in tail.split(",\n        sl_epoch")[0].splitlines() if s)
    boolean = {"write","paused","persistent","busy","screen","menu","playback"}
    fields = [k for k,v in json.loads(fmt.replace("%d","0")).items() if v == 0]
    assert len(fields)==32 and boolean.issubset(fields)
    upper = len(fmt % tuple(1 if k in boolean else -2147483648 for k in fields))
    assert upper < 640
    print("PASS JSON upper bound",upper,"+ 1 terminator, limit 640")
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        src = Path(d) / 'check.c'
        exe = Path(d) / 'check'
        src.write_text(compile_fixture())
        subprocess.run(["gcc","-std=c11","-O2","-Wall","-Wextra","-Werror",
                        "-Wno-unused-parameter","-Wno-unused-function","-Wno-unused-variable",
                        "-fno-sanitize-recover=all","-fsanitize=address,undefined","-no-pie",
                        "-I",HERE,"-idirafter",SRC,src,"-o",exe],check=True,
                       env={**os.environ, "TMPDIR":d})
        result = subprocess.check_output([exe],text=True)
    for line in result.splitlines():
        if not line.startswith("{"):
            print(line)
            continue
        sample = json.loads(line)
        assert sample["build"] == "S30.1"
        if sample["token"]:
            assert sample["write"] == 1 and sample["lab"] in [0,1,2]
            assert all(name in sample for name in ("lab_seq","lab_result","lab_frame","menu","playback"))
        else:
            assert sorted(sample) == ["build","magic","token","write"]
        print("PASS status JSON length",len(line),"Lab mode",sample.get("lab","redacted"))
    print("PASS ASan + UBSan; mocked transfers, GUI and shutter only")


if __name__ == "__main__":
    main()
