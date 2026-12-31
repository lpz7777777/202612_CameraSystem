"""Optional IWiaItemExtras::Escape transport for WIA PTP camera drivers."""
from contextlib import contextmanager
from struct import Struct

from ._com import C, Interface, Variant, U32, VOID, PTR, REF, ole, aut
from ._wire import WpdError, USB_ID, OPCODE, MAX_BLOCK, validate

MANAGER = ("IWiaDevMgr", "a1f4e726-8cf1-11d1-bf92-0060081ed811", "5eb2502a-8cf1-11d1-bf92-0060081ed811")
EXTRAS = ("IWiaItemExtras", "6291ef2c-36ef-4532-876a-8e132593778d")
# The WDK's ptpusd.h uses pack(1). The optional payload is not part of
# SIZEOF_REQUIRED_VENDOR_DATA_IN or SIZEOF_REQUIRED_VENDOR_DATA_OUT.
REQUEST = Struct("<H9I")
RESPONSE = Struct("<H7I")
NEXT = {"read": 3, "write": 4, "none": 5}


class PropSpec(C.Structure):
    _fields_ = [("kind", U32), ("id_or_name", VOID)]


def _names(properties):
    ids = (2, 3, 4, 7, 16)  # WIA_DIP_DEV_ID, VEND_DESC, DEV_DESC, DEV_NAME, PNP_ID
    specs = (PropSpec * len(ids))(*(PropSpec(1, key) for key in ids))
    values = (Variant * len(ids))()
    try:
        properties.call(3, [U32, PTR(PropSpec), PTR(Variant)], len(ids), specs, values)
        return [C.wstring_at(v.ptr) if v.vt in (8, 31) and v.ptr else "" for v in values]
    finally:
        for v in values:
            ole.PropVariantClear(REF(v))


def devices():
    result = []
    with Interface.create(*MANAGER, context=4) as manager:
        items = VOID()
        manager.call(3, [U32, PTR(VOID)], 0x10, REF(items))  # WIA_DEVINFO_ENUM_LOCAL
        with Interface(items, "IEnumWIA_DEV_INFO") as enum:
            for _ in range(4096):
                info, count = VOID(), U32()
                enum.call(3, [U32, PTR(VOID), PTR(U32)], 1, REF(info), REF(count))
                if count.value == 0:
                    break
                with Interface(info, "IWiaPropertyStorage") as properties:
                    device, vendor, desc, name, pnp = _names(properties)
                    if device and USB_ID.search(pnp):
                        result.append(dict(id="wia:" + device, name=name,
                                           manufacturer=vendor, description=desc))
            else:
                raise WpdError("WIA 设备数超限")
    return result


def _escape(extra, args, phase, data):
    validate(args, phase, data)
    request = REQUEST.pack(OPCODE, 0, 0, *args, 5, NEXT[phase]) + data
    size = RESPONSE.size + (MAX_BLOCK if phase == "read" else 0)
    answer = C.create_string_buffer(size)
    actual = U32()
    extra.call(4, [U32, C.c_char_p, U32, VOID, U32, PTR(U32)],
               0x0100, request, len(request), answer, size, REF(actual))
    if not RESPONSE.size <= actual.value <= size:
        raise WpdError("WIA 响应长度无效，请确认驱动支持 PTP 扩展")
    code, _, _, *params = RESPONSE.unpack_from(answer)
    if code == 0:
        raise WpdError("WIA 未返回 PTP 响应码")
    return code, params, answer.raw[RESPONSE.size:actual.value]


@contextmanager
def session(identity):
    if identity not in {x["id"] for x in devices()}:
        raise WpdError("WIA 列表中没有指定的 EOS 700D，请重新枚举")
    with Interface.create(*MANAGER, context=4) as manager:
        item = VOID()
        key = aut.SysAllocString(identity[4:])
        if not key:
            raise WpdError("WIA 无法分配设备标识")
        try:
            manager.call(4, [VOID, PTR(VOID)], key, REF(item))
        finally:
            aut.SysFreeString(key)
        with Interface(item, "IWiaItem") as root, root.query(*EXTRAS) as extra:
            yield lambda args, phase, data: _escape(extra, args, phase, data)
