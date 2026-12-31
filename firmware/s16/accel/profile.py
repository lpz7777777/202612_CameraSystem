#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the local Gold 200 reference pipeline. No writes outside a temp folder."""
import json
import sys
import tempfile
from pathlib import Path

root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/"private/organization"))
import profile_s15


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)
        profile_s15.BASE=path
        records=[]
        for name in ("s15a","s16"):
            profile_s15.check(name,path)
            records.append(json.loads((path/(name+"-3088-arm.json")).read_text()))
        old,new=records
        for key in ("sha256","preview_rgb_sha256","cache_pixels_sha256"):
            assert old[key]==new[key]
        assert old["total"]>new["total"]
        print("PASS Gold 200, identical image and preview, %.2f%% fewer ARM slots"%
              (100-100*new["total"]/old["total"]))
