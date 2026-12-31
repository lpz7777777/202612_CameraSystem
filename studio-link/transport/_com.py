"""Minimal Windows COM bindings. This module is loaded only in a worker process."""
import ctypes as C
import uuid
from contextlib import contextmanager

from ._wire import WpdError

VOID = C.c_void_p
U32, U64, HR = C.c_uint32, C.c_uint64, C.c_int32
WSTR, REF = C.c_wchar_p, C.byref
PTR, SIZE = C.POINTER, C.sizeof


class Guid(C.Structure):
    _fields_ = [("first", U32), ("second", C.c_uint16), ("third", C.c_uint16),
                ("tail", C.c_uint8 * 8)]

    @classmethod
    def parse(cls, value):
        return cls.from_buffer_copy(uuid.UUID(value).bytes_le)


class Key(C.Structure):
    _fields_ = [("fmtid", Guid), ("pid", U32)]


class _PropValue(C.Union):
    # Only UI4 and string pointers are read. Reserve the complete counted
    # array arm for COM to write any PROPVARIANT, including on x64.
    _fields_ = [("u32", U32), ("u64", U64), ("ptr", VOID), ("array", VOID * 2)]


class Variant(C.Structure):
    _anonymous_ = ("value",)
    _fields_ = [("vt", C.c_uint16), ("reserved", C.c_uint16 * 3), ("value", _PropValue)]


if SIZE(Guid) != 16 or SIZE(Key) != 20 or SIZE(Variant) != 8 + 2 * SIZE(VOID):
    raise WpdError("Windows COM 数据结构大小不符")

ole = C.WinDLL("ole32.dll")
ole.CoInitializeEx.argtypes = [VOID, U32]
ole.CoInitializeEx.restype = HR
ole.CoUninitialize.argtypes = []
ole.CoUninitialize.restype = None
ole.CoCreateInstance.argtypes = [PTR(Guid), VOID, U32, PTR(Guid), PTR(VOID)]
ole.CoCreateInstance.restype = HR
ole.CoTaskMemFree.argtypes = [VOID]
ole.CoTaskMemFree.restype = None
ole.PropVariantClear.argtypes = [PTR(Variant)]
ole.PropVariantClear.restype = HR
aut = C.WinDLL("oleaut32.dll")
aut.SysAllocString.argtypes = [WSTR]
aut.SysAllocString.restype = VOID
aut.SysFreeString.argtypes = [VOID]
aut.SysFreeString.restype = None

_HINT = {
    0x80070005: "访问被拒绝，请退出 EOS Utility、照片导入等程序后检查 Windows 设备权限",
    0x80070020: "设备正被占用，请退出 EOS Utility 或其他导入软件",
    0x800700aa: "设备忙，请稍候并检查相机",
    0x8007048f: "设备已断开，请检查 USB 连接",
    0x80070490: "设备或必需的返回字段不存在",
    0x80070032: "此驱动不支持该扩展，可断开会话后手动尝试另一种后端",
    0x80004001: "接口未实现，可断开会话后手动尝试另一种后端",
    0x80004002: "接口不可用，请确认 WIA 或 WPD 驱动支持",
    0x80040154: "系统未注册此相机接口，请检查 WIA 服务和 Windows 可选组件",
    0x80070057: "驱动拒绝参数，请确认驱动支持厂商扩展",
}


def check(status, where):
    if status < 0:
        code = status & 0xffffffff
        reason = _HINT.get(code, "请检查连接及相机状态")
        raise WpdError(f"{where} 失败 (0x{code:08X})，{reason}")
    return status


@contextmanager
def apartment():
    check(ole.CoInitializeEx(None, 0), "CoInitializeEx")
    try:
        yield
    finally:
        ole.CoUninitialize()


class Interface:
    """A single owned COM reference. Call signatures follow the SDK vtable."""
    def __init__(self, pointer, label):
        if not pointer:
            raise WpdError(f"未返回 {label} 接口")
        self.pointer = pointer
        self.label = label

    @classmethod
    def create(cls, name, clsid, iid, context=1):
        p = VOID()
        check(ole.CoCreateInstance(REF(Guid.parse(clsid)), None, context,
                                   REF(Guid.parse(iid)), REF(p)), name)
        return cls(p, name)

    def call(self, index, signature, *args, optional=False):
        function = C.cast(self.pointer, PTR(PTR(VOID)))[0][index]
        raw = C.WINFUNCTYPE(HR, VOID, *signature)(function)
        hr = raw(self.pointer, *args)
        if optional and (hr & 0xffffffff) == 0x80070490:  # HRESULT_FROM_WIN32(ERROR_NOT_FOUND)
            return None
        return check(hr, f"{self.label}[{index}]")

    def query(self, name, iid):
        p = VOID()
        self.call(0, [PTR(Guid), PTR(VOID)], REF(Guid.parse(iid)), REF(p))
        return Interface(p, name)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        if self.pointer:
            self.call(2, [])  # IUnknown::Release
            self.pointer = None
