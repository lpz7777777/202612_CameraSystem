"""Install the 700D offline quick controls in an S9 source staging tree."""

from pathlib import Path
from shutil import copyfile

SOURCE = Path(__file__).resolve().parents[1] / "firmware" / "s10" / "popup_params.inc"
DUMMY = "REGISTER_PROP_HANDLER(PROP_WB_MODE_PH, NULL);"
OBSERVER = """/* Studio 700D: keep photo WB separate from LiveView WB. */
PROP_INT(PROP_WB_MODE_PH, studio_pop_wb_ph);

int studio_pop_scalar(unsigned property)
{
    return prop_get_prop_len(property) == 4;
}"""


def apply(src):
    src = Path(src)
    target = src / "property.c"
    code = target.read_text(encoding="utf-8")
    if OBSERVER not in code:
        if code.count(DUMMY) != 1:
            raise RuntimeError("Expected exactly one photo WB dummy handler in property.c")
        target.write_text(code.replace(DUMMY, OBSERVER), encoding="utf-8")
    copyfile(SOURCE, src / SOURCE.name)
