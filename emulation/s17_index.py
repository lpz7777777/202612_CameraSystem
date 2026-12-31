#!/usr/bin/env python3
"""S17 failure handling and 13 pages of historical IFD1 thumbnails in QEMU."""
import time

from s17_gallery import GRID, delivered, fixture, output, q, wait_for


def main():
    out = output("index")
    with fixture(out, headers=True) as (key, snap, read, fields, images):
        def wait(label, pos, level, tiles):
            def ready(s):
                return (delivered(s) and s["pview_count"] == len(images)
                        and s["pview_pos"] == pos and s["pv_zoom"] == level
                        and s["pv_tiles"] == tiles
                        and (level == GRID or (s["pv_kind"] == 4 and not s["pv_quality"])))
            status = wait_for(label, ready, read, fields, snap)
            print(label, status["pview_pos"], status["pv_tiles"], status["pv_kind"], flush=True)
            return status

        key("9", 5.5)
        key("p", .8)
        first = wait("bad-main", 0, 0, 0)
        snap("bad-main")
        time.sleep(1)
        q.require(read("pview_fallbacks")["pview_fallbacks"] == first["pview_fallbacks"], "bad JPEG retry loop")
        key("q", .7)
        for row in range(0, len(images), 9):
            if row:
                for _ in range(3):
                    key("down", .29)
            wait(f"grid-{row//9+1}", row, GRID, min(row+9, len(images)))
            if row in (0, 108):
                snap(f"grid-{row//9+1}")
        key("right", .3)
        key("right", .7)
        wait("wrap", 0, GRID, len(images)+9)
        key("spc", .5)
        wait("bad-again", 0, 0, len(images)+9)
        snap("bad-again")
        key("m", 1.4)
        q.require(not read("lab_viewing")["lab_viewing"], "bad JPEG exit")
    print("PASS all 110 IFD1 tiles, wrap, main JPEG truncated, no single thumbnail, no DCIM changes")


if __name__ == "__main__":
    main()
