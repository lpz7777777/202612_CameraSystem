"""Adapt the S28 Unicorn memory migration tests to S30's boot table size."""
from pathlib import Path
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
WORK = Path.home() / "ml700d-work"


def elf_path(tag):
    return Path((WORK / (tag + ".path")).read_text().strip()) / "platform/700D.115/build/magiclantern"


def inspect(tag):
    with elf_path(tag).open("rb") as f:
        elf = ELFFile(f)
        syms = elf.get_section_by_name(".symtab")
        reserve = syms.get_symbol_by_name("_bss_end")[0]["st_value"] - syms.get_symbol_by_name("_start")[0]["st_value"]
        missing = {s.name for s in syms.iter_symbols() if s.name and s["st_shndx"] == "SHN_UNDEF"}
        tables = set()
        for cu in elf.get_dwarf_info().iter_CUs():
            if not cu.get_top_DIE().attributes["DW_AT_name"].value.endswith(b"mem.c"):
                continue
            for die in cu.iter_DIEs():
                attrs = die.attributes
                if die.tag == "DW_TAG_structure_type" and "DW_AT_name" in attrs and "DW_AT_byte_size" in attrs:
                    if attrs["DW_AT_name"].value == b"studio_tables":
                        tables.add(attrs["DW_AT_byte_size"].value)
    assert tables == {20272 + 64*16 + 32*20 + 64*4 + 64*8}, tables
    print(tag,"boot bytes",reserve,"struct studio_tables",tables.pop())
    return reserve,missing


if __name__ == "__main__":
    assert __debug__
    before, unresolved = inspect("s30")
    after, current = inspect("s30a")
    assert current == unresolved, current ^ unresolved
    print("PASS unchanged undefined symbol list; added boot bytes",after-before)
    # No other expectations change. Keep the original bounds, error injection,
    # allocator, counters, property registration and memory migration checks.
    case = HERE.parents[2] / "s28/ram/test_arm.py"
    text = case.read_text()
    assert text.count("TABLE=20272") == 1
    env = dict(__name__="s30a_ram",__file__=str(case))
    exec(compile(text.replace("TABLE=20272","TABLE=22704"), str(case), "exec"),env)
    image = env["elf"](elf_path("s30a").parents[3],"S30.1")
    for i in range(64):
        env["trial"](image,i,props={0:1,37:72,63:256}.get(i))
    print("PASS ARM 64 cursors, 16 slots, canaries, history, locks, property limits 1/72/256")
    env["trial"](image,63,free=env["MIN_FREE"])
    env["trial"](image,0,region=env["MIN_REGION"])
    env["trial"](image,5,bad=True)
    print("PASS ARM strict reserve, contiguous-region limit, allocator failure and rollback")
