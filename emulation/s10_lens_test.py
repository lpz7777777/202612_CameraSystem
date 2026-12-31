#!/usr/bin/env python3
"""Unicorn component test for the S10 lens/EV option tables.

WSL: python3 -B emulation/s10_lens_test.py
The QEMU 700D has no simulated lens. Run the linked ARM option and
permission functions separately, supplying lens reports and Canon C.Fn
responses in memory. This cannot verify real lens or actuator behavior.
"""
import sys
from unittest.mock import patch

import run
from s10_write_test import WORK, layout
from studio_check import require

sys.path.append(str(run.PROJECT / "tools"))
sys.path.append(str(WORK / "env/usr/lib/python3/dist-packages"))
with patch.object(sys, "argv", [sys.argv[0], "--s10"]):
    from arm_test import (ARM, DIR, TEMP, UC_HOOK_CODE, UC_ARM_REG_R0, UC_ARM_REG_R1,
                          UC_ARM_REG_LR, UC_ARM_REG_PC)

ISO, WB, AF, QUALITY, DRIVE, EC, STYLE, AV, TV = range(9)


def main():
    a = ARM(None)
    fields = layout(run.BUILDS["s10"], DIR.parents[2])

    def report(name, value):
        address, width = fields[name]
        a.uc.mem_write(address, value.to_bytes(width, "little"))

    def canon(cpu, address, size, name):
        if name == "GetCFnData":
            require(cpu.reg_read(UC_ARM_REG_R0) == 0, "unexpected C.Fn group")
            value = {1: half, 3: htp}[cpu.reg_read(UC_ARM_REG_R1)]
        else:
            require(name == "studio_pop_scalar", "unexpected component shim")
            value = scalar
        cpu.reg_write(UC_ARM_REG_R0, value)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for name in ("GetCFnData", "studio_pop_scalar"):
        address = a.sym[name]
        a.uc.hook_add(UC_HOOK_CODE, canon, name, address, address)

    half, htp, scalar = 0, 0, 1
    for ident, expected in enumerate([9, 8, 3, 3, 5, 31, 10, 0, 52]):
        count = a.call("pop_count", ident)
        require(count == expected, f"option count for {ident}")
        for bad in (count, 0xFFFFFFFF):
            require(a.text(a.call("pop_name", ident, bad)) == "--", "invalid index")
    require(not a.call("pop_count", 9), "invalid parameter")
    report("shooting_mode", 2)
    require(not a.call("pop_can_set", AV), "absent lens")
    htp = 1
    require(a.call("pop_count", ISO) == 8 and a.text(a.call("pop_name", ISO, 1)) == "200",
            "highlight tone priority should remove ISO 100")
    htp = 0
    report("lens_exists", 1)
    for half in (0, 1):
        require(a.call("pop_count", EC) == (21 if half else 31), "EC steps")
        require(a.call("pop_count", TV) == (35 if half else 52), "TV steps")
        residues = (0, 4) if half else (0, 3, 5)
        for low, high, edges in ((37, 80, ("F3.5", "F22")), (48, 91, ("F5.6", "F36")),
                                 (41, 87, ("F4.2", "F30.6"))):
            report("raw_aperture_min", low)
            report("raw_aperture_max", high)
            values = [v for v in range(low, high + 1) if v in (low, high) or v % 8 in residues]
            require(a.call("pop_count", AV) == len(values), "lens range")
            labels = []
            for index, raw in enumerate(values):
                report("raw_aperture", raw)
                require(a.call("pop_current", AV) == index, f"aperture index {raw}")
                labels.append(a.text(a.call("pop_name", AV, index)))
                require(a.call("pop_find", AV, index, TEMP, 0) == index and
                        a.word(a.word(TEMP)) == raw, f"aperture raw {raw}")
            require((labels[0], labels[-1]) == edges and len(set(labels)) == len(labels),
                    f"aperture labels {labels}")
            print("PASS", "1/2" if half else "1/3", "EV", *labels)
    for mode in range(5):
        report("shooting_mode", mode)
        allowed = [i for i in range(9) if a.call("pop_can_set", i)]
        expected = [i for i in range(9) if mode < 4 and i not in (AF, QUALITY)
                    and (i != EC or mode != 3) and (i != AV or mode in (2, 3))
                    and (i != TV or mode in (1, 3))]
        require(allowed == expected, f"write permissions for mode {mode}")
    report("shooting_mode", 3)
    scalar = 0
    require(not any(a.call("pop_can_set", i) for i in range(9)), "missing property data")
    print("PASS no lens, HTP, mode permissions, unknown property lengths")


if __name__ == "__main__":
    main()
