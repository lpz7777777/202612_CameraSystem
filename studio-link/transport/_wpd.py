"""Windows Portable Devices MTP class driver. No USB driver replacement."""
from contextlib import contextmanager

from ._com import C, Interface, Key, Guid, Variant, HR, U32, U64, WSTR, VOID, PTR, REF, ole, check
from ._wire import (WpdError, USB_ID, transfer, OP, ARGS, CODE, PARAMS, COOKIE, TOTAL, GOT,
                    SENT, BLOCK, OPTIMAL, MAX_BLOCK, READ, WRITE, END)

MANAGER = ("IPortableDeviceManager", "0af10cec-2ecd-4b92-9581-34f6ae0637f3", "a1567595-4c2f-4574-a6fa-ecef917b9a40")
DEVICE = ("IPortableDevice", "f7c0039a-4762-488a-b4b3-760ef9a1ba9b", "625e2df8-6392-4cf0-9ad1-3cfa5f17775c")
VALUES = ("IPortableDeviceValues", "0c15d503-d017-47ce-9016-7b3f978721cc", "6848f6f2-3155-4f86-b6f5-263eeeab3143")
COLLECTION = ("IPortableDevicePropVariantCollection", "08a99e2f-6d6d-4b80-af5a-baf2bcbe4cb9", "89b2e422-4f1b-4316-bcef-a44afea83eb3")
CLIENT = Guid.parse("204d9f0c-2292-4080-9f42-40664e70f859")
COMMON = Guid.parse("f0422a9c-5dc8-4440-b5bd-5df28835658a")
MTP = Guid.parse("4d545058-1a2e-4106-a357-771e0819fc56")
K = PTR(Key)


def _name(manager, index, device_id):
    size = U32()
    try:
        manager.call(index, [WSTR, WSTR, PTR(U32)], device_id, None, REF(size))
        if 0 < size.value <= 16384:
            buffer = C.create_unicode_buffer(size.value)
            manager.call(index, [WSTR, WSTR, PTR(U32)], device_id, buffer, REF(size))
            return buffer.value
    except WpdError:
        pass  # A friendly name can be missing. Identification uses USB VID/PID.
    return ""


def devices():
    with Interface.create(*MANAGER) as mgr:
        mgr.call(4, [])
        count = U32()
        mgr.call(3, [PTR(VOID), PTR(U32)], None, REF(count))
        if count.value > 4096:
            raise WpdError("WPD 设备数超限")
        ids = (VOID * count.value)()
        result = []
        try:
            if count.value:
                mgr.call(3, [PTR(VOID), PTR(U32)], ids, REF(count))
            for ptr in ids:
                if not ptr:
                    continue
                identity = C.wstring_at(ptr)
                if USB_ID.search(identity):
                    result.append(dict(id=identity, name=_name(mgr, 5, identity),
                                       manufacturer=_name(mgr, 7, identity),
                                       description=_name(mgr, 6, identity)))
        finally:
            for ptr in ids:
                ole.CoTaskMemFree(ptr)
        return result


def _set(values, pid, value):
    key = REF(Key(MTP, pid))
    if pid == ARGS:
        with Interface.create(*COLLECTION) as params:
            for n in value:
                v = Variant()
                v.vt, v.u32 = 19, n  # VT_UI4
                params.call(5, [PTR(Variant)], REF(v))
            values.call(33, [K, VOID], key, params.pointer)
    elif pid == TOTAL:
        values.call(13, [K, U64], key, value)
    elif pid == COOKIE:
        values.call(7, [K, WSTR], key, value)
    elif pid == BLOCK:
        values.call(29, [K, C.c_char_p, U32], key, value, len(value))
    else:
        values.call(9, [K, U32], key, value)


def _get(values, pid):
    key = REF(Key(MTP, pid))
    if pid in (ARGS, PARAMS):
        ptr = VOID()
        if values.call(34, [K, PTR(VOID)], key, REF(ptr), optional=True) is None:
            return None
        with Interface(ptr, COLLECTION[0]) as params:
            size = U32()
            params.call(3, [PTR(U32)], REF(size))
            if size.value > 5:
                raise WpdError("PTP 返回参数过多")
            nums = []
            for index in range(size.value):
                v = Variant()
                try:
                    params.call(4, [U32, PTR(Variant)], index, REF(v))
                    if v.vt != 19:
                        raise WpdError("PTP 参数类型错误")
                    nums.append(v.u32)
                finally:
                    ole.PropVariantClear(REF(v))
            return nums
    if pid == COOKIE:
        ptr = VOID()
        try:
            if values.call(8, [K, PTR(VOID)], key, REF(ptr), optional=True) is None:
                return None
            return C.wstring_at(ptr) if ptr else ""
        finally:
            ole.CoTaskMemFree(ptr)
    if pid == BLOCK:
        ptr, size = VOID(), U32()
        try:
            values.call(30, [K, PTR(VOID), PTR(U32)], key, REF(ptr), REF(size))
            if size.value > MAX_BLOCK or (size.value and not ptr):
                raise WpdError("驱动返回数据大小无效")
            return C.string_at(ptr, size.value) if size.value else b""
        finally:
            ole.CoTaskMemFree(ptr)
    kind, index = (U64, 14) if pid == TOTAL else (U32, 10)
    number = kind()
    if values.call(index, [K, PTR(kind)], key, REF(number), optional=True) is None:
        return None
    return number.value


def _send(device, command, fields):
    out = VOID()
    with Interface.create(*VALUES) as req:
        req.call(27, [K, PTR(Guid)], REF(Key(COMMON, 1001)), REF(MTP))
        req.call(9, [K, U32], REF(Key(COMMON, 1002)), command)
        for k, v in fields.items():
            _set(req, k, v)
        device.call(4, [U32, VOID, PTR(VOID)], 0, req.pointer, REF(out))
    with Interface(out, VALUES[0]) as r:
        status = HR()
        r.call(20, [K, PTR(HR)], REF(Key(COMMON, 1003)), REF(status))
        check(status.value, f"WPD MTP {command}")
        if command in (12, END):
            keys = (CODE, PARAMS)
        elif command in (13, 14):
            cookie = _get(r, COOKIE)
            if not cookie:
                keys = (CODE, PARAMS)
            else:
                keys = (COOKIE, OPTIMAL, TOTAL) if command == 13 else (COOKIE, OPTIMAL)
        elif command == READ:
            keys = (GOT, BLOCK) if _get(r, GOT) else (GOT,)
        elif command == WRITE:
            keys = (SENT,)
        else:
            raise WpdError("未知 WPD 命令")
        result = {}
        for k in keys:
            value = _get(r, k)
            if value is not None:
                result[k] = value
        return result


@contextmanager
def session(identity):
    if identity not in {x["id"] for x in devices()}:
        raise WpdError("WPD 列表中没有指定的 EOS 700D，请重新枚举")
    with Interface.create(*DEVICE) as dev:
        with Interface.create(*VALUES) as info:
            info.call(7, [K, WSTR], REF(Key(CLIENT, 2)), "Studio 700D Link")
            for key, value in [(3, 1), (4, 0), (5, 0), (8, 0x20000)]:
                info.call(9, [K, U32], REF(Key(CLIENT, key)), value)
            dev.call(3, [WSTR, VOID], identity, info.pointer)
        try:
            yield lambda args, phase, data: transfer(
                lambda cmd, fields: _send(dev, cmd, fields), args, phase, data)
        finally:
            dev.call(8, [])  # Close
