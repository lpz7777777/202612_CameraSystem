"""Run with python -B -X utf8 -m unittest transport.test_transport -v.

Uses real local Windows COM value bags but never opens a camera, sends an
operation to a hardware driver, changes installed drivers or opens any card.
"""
import ctypes as C
import os
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

import transport as public
from . import _wire as t

if os.name == "nt":
    from . import _com as com, _wia as wia, _wpd as wpd


STATUS = [1, 0, 0, 0, 0]
UPLOAD = [4, 6, 0, 6, 0x87654321]
CLEAR = [5, 0, 0, 0, 0x87654321]


class WireTests(unittest.TestCase):
    def test_usb_match(self):
        for path in (r"\\?\usb#vid_04a9&pid_3272#masked",
                     r"USB\VID_04A9&PID_3272&MI_00\0001"):
            self.assertTrue(t.USB_ID.search(path))
        for path in ("vid_04a9&pid_32722", r"USB\VID_04A9&PID_3270", r"USB\VID_9999&PID_3272"):
            self.assertFalse(t.USB_ID.search(path))

    def test_invalid_requests_never_reach_driver(self):
        for args, phase, payload in [
            ([1], "read", b""), ([1] * 6, "read", b""), ([0] * 5, "none", b""),
            (STATUS, "write", b"123"), ([1, 1, 0, 0, 0], "read", b""),
            ([1, 0, 0, 0, 0x100000000], "read", b""),
            ([1, 0, 0, 0, -1], "read", b""), ([True] * 5, "read", b""),
            ([1, 0, 0, 0, 1], "read", b""), ([2, 1, 0, 0, 0], "read", b""),
            ([2, 1, 1, 0, 1], "read", b""), ([3, 1, 0, 0, 1], "read", b""),
            ([3, 1, 0xffffffff, 2, 1], "read", b""),
            ([3, 1, 0, 16385, 1], "read", b""),
            ([4, 4194305, 0, 1, 1], "write", b"x"),
            ([4, 8, 5, 4, 1], "write", b"Test"),
            (UPLOAD, "write", b"bad"), (CLEAR, "none", b"abc"),
            ([5, 0, 1, 0, 1], "none", b""),
            ([7, 0, 0, 0, 1], "none", b""),
            ([7, 13, 0, 0, 1], "none", b""),
            ([7, 12, 0, 1, 1], "none", b""),
            ([7, 12, 0x80000000, 0, 1], "none", b""),
            ([7, 12, 0, 0, 0], "none", b""),
            ([7, 12, 0, 0, 1], "none", b"x"),
        ]:
            with self.subTest(args=args), self.assertRaises(t.WpdError):
                t.transfer(lambda *a: self.fail("driver called"), args, phase, payload)

    def test_no_phase(self):
        # S38 fixed diagnostic. The transport permits the command shape
        # only. Standalone validation does not authorize a camera action.
        t.validate([7, 12, 0x7fffffff, 0, 1], "none", b"")
        def send(op, request):
            self.assertEqual(op, 12)
            self.assertEqual(request, {t.OP: 0x9997, t.ARGS: CLEAR})
            return {t.CODE: 0x2001, t.PARAMS: [1, 2]}
        self.assertEqual(t.transfer(send, CLEAR, "none", b""), (0x2001, [1, 2], b""))

    def test_immediate_ptp_error(self):
        self.assertEqual(t.transfer(lambda *a: {t.CODE: 0x2005}, STATUS, "read", b""),
                         (0x2005, [], b""))

    def test_known_and_unknown_lengths(self):
        for total, parts in [(6, [b"12", b"345", b"6"]),
                             (0xffffffff, [b"123", b"456", b""])]:
            commands = []
            def send(op, fields):
                commands.append(op)
                if op == 13:
                    return {t.COOKIE: "opaque", t.OPTIMAL: 3, t.TOTAL: total}
                self.assertEqual(fields[t.COOKIE], "opaque")
                if op == 15:
                    chunk = parts.pop(0)
                    return {t.GOT: len(chunk), t.BLOCK: chunk.ljust(fields[t.WANT], b"\x00")}
                return {t.CODE: 0x2001}
            self.assertEqual(t.transfer(send, STATUS, "read", b""), (0x2001, [], b"123456"))
            self.assertEqual(commands, [13, 15, 15, 15, 17])

    def test_short_or_invalid_read_closes_context(self):
        for result in ({t.GOT: 0}, {t.GOT: 3, t.BLOCK: b"1"}, {t.GOT: 9, t.BLOCK: b"x"*9}):
            commands = []
            def send(op, fields):
                commands.append(op)
                if op == 13:
                    return {t.COOKIE: "id", t.TOTAL: 6}
                return result
            with self.assertRaises(t.WpdError):
                t.transfer(send, STATUS, "read", b"")
            self.assertEqual(commands, [13, 15, 17])

    def test_write_advances_only_acknowledged_bytes(self):
        commands, data = [], bytearray()
        def send(op, fields):
            commands.append(op)
            if op == 14:
                self.assertEqual(fields[t.TOTAL], 6)
                return {t.COOKIE: "one", t.OPTIMAL: 3}
            if op == 16:
                piece = fields[t.BLOCK][:2]
                data.extend(piece)
                return {t.SENT: len(piece)}
            return {t.CODE: 0x2001}
        self.assertEqual(t.transfer(send, UPLOAD, "write", b"ABCDEF"), (0x2001, [], b""))
        self.assertEqual(commands, [14, 16, 16, 16, 17])
        self.assertEqual(data, b"ABCDEF")

    def test_write_failure_no_retry(self):
        commands = []
        def send(op, fields):
            commands.append(op)
            if op == 14:
                return {t.COOKIE: "one"}
            raise t.WpdError("test unplug")
        with self.assertRaisesRegex(t.WpdError, "unplug"):
            t.transfer(send, UPLOAD, "write", b"ABCDEF")
        self.assertEqual(commands, [14, 16, 17])

    def test_unknown_oversize_no_allocation(self):
        for total in (None, 2**30, 0xffffffff):
            def send(op, fields):
                if op == 13:
                    return {t.COOKIE: "one", t.TOTAL: total}
                if op == 15:
                    size = fields[t.WANT]
                    return {t.GOT: size, t.BLOCK: bytes(size)}
                return {t.CODE: 0x2001}
            with self.assertRaises(t.WpdError):
                t.transfer(send, STATUS, "read", b"")

    def test_requires_cookie_and_response(self):
        for result in ({}, {t.CODE: 0x2001}, {t.CODE: 0x2005, t.PARAMS: [2]*6}):
            with self.assertRaises(t.WpdError):
                t.transfer(lambda *a: result, STATUS, "read", b"")


@unittest.skipUnless(os.name == "nt", "COM requires Windows")
class NativeTests(unittest.TestCase):
    def test_enumeration_only(self):
        for backend in ("wpd", "wia"):
            rows = public.enumerate_devices(backend=backend)
            self.assertIsInstance(rows, list)
            self.assertTrue(all({"id", "name", "manufacturer", "description"} <= row.keys() for row in rows))
            print(f"offline {backend}: {len(rows)} EOS 700D endpoints, no camera opened")

    def test_native_values(self):
        with com.apartment(), com.Interface.create(*wpd.VALUES) as bag:
            self.assertIsNone(wpd._get(bag, t.PARAMS))
            for key, value in [(t.ARGS, [1, 2, 3, 0, 0xffffffff]), (t.OP, t.OPCODE),
                               (t.COOKIE, "会话"), (t.TOTAL, 2**34 + 31), (t.BLOCK, bytes(range(256))*64)]:
                wpd._set(bag, key, value)
                self.assertEqual(wpd._get(bag, key), value)
        self.assertEqual(wia.REQUEST.size, 38)
        self.assertEqual(wia.RESPONSE.size, 30)
        self.assertEqual(C.sizeof(wia.PropSpec), 2 * C.sizeof(C.c_void_p))

    def test_wpd_native_marshalling(self):
        # Only SendCommand is intercepted. Its inputs/outputs are Windows COM
        # property bags, including the PROPVARIANT collection and VT_UI8 total.
        calls = []
        class FakeDriver:
            def call(driver, i, spec, flags, raw, result):
                self.assertEqual((i, flags), (4, 0))
                req = com.Interface(raw, "borrowed")
                cat, command = com.Guid(), com.U32()
                req.call(28, [wpd.K, com.PTR(com.Guid)], com.REF(com.Key(wpd.COMMON, 1001)), com.REF(cat))
                self.assertEqual(bytes(cat), bytes(wpd.MTP))
                req.call(10, [wpd.K, com.PTR(com.U32)], com.REF(com.Key(wpd.COMMON, 1002)), com.REF(command))
                cmd = command.value
                calls.append(cmd)
                bag = com.Interface.create(*wpd.VALUES)
                C.cast(result, com.PTR(com.VOID))[0] = bag.pointer.value
                bag.call(19, [wpd.K, com.HR], com.REF(com.Key(wpd.COMMON, 1003)), 0)
                if cmd in (12, 13, 14):
                    self.assertEqual(wpd._get(req, t.OP), t.OPCODE)
                    self.assertEqual(wpd._get(req, t.ARGS), {12: CLEAR, 13: STATUS, 14: UPLOAD}[cmd])
                if cmd in (13, 14):
                    wpd._set(bag, t.COOKIE, "123")
                    if cmd == 13:
                        wpd._set(bag, t.TOTAL, 6)
                    else:
                        self.assertEqual(wpd._get(req, t.TOTAL), 6)
                if cmd in (15, 16, 17):
                    self.assertEqual(wpd._get(req, t.COOKIE), "123")
                if cmd == 15:
                    self.assertEqual(wpd._get(req, t.BLOCK), bytes(6))
                    wpd._set(bag, t.BLOCK, b"ABCDEF")
                    wpd._set(bag, t.GOT, 6)
                if cmd == 16:
                    self.assertEqual(wpd._get(req, t.BLOCK), b"ABCDEF")
                    wpd._set(bag, t.SENT, 6)
                if cmd in (12, 17):
                    wpd._set(bag, t.CODE, 0x2001)
                    with com.Interface.create(*wpd.VALUES) as source:
                        wpd._set(source, t.ARGS, [1, 2])
                        cp = com.VOID()
                        source.call(34, [wpd.K, com.PTR(com.VOID)], com.REF(com.Key(wpd.MTP, t.ARGS)), com.REF(cp))
                        with com.Interface(cp, "collection"):
                            bag.call(33, [wpd.K, com.VOID], com.REF(com.Key(wpd.MTP, t.PARAMS)), cp)
        with com.apartment():
            send = lambda op, d: wpd._send(FakeDriver(), op, d)
            self.assertEqual(t.transfer(send, STATUS, "read", b""), (0x2001, [1, 2], b"ABCDEF"))
            self.assertEqual(t.transfer(send, UPLOAD, "write", b"ABCDEF"), (0x2001, [1, 2], b""))
            self.assertEqual(t.transfer(send, CLEAR, "none", b""), (0x2001, [1, 2], b""))
        self.assertEqual(calls, [13, 15, 17, 14, 16, 17, 12])

    def test_wpd_driver_hresult(self):
        # SendCommand itself can succeed even if the driver has no MTP extension.
        class UnsupportedDriver:
            def call(driver, i, spec, flags, raw, result):
                bag = com.Interface.create(*wpd.VALUES)
                C.cast(result, com.PTR(com.VOID))[0] = bag.pointer.value
                bag.call(19, [wpd.K, com.HR], com.REF(com.Key(wpd.COMMON, 1003)), 0x80004001)
        with com.apartment(), self.assertRaisesRegex(t.WpdError, "80004001"):
            t.transfer(lambda cmd, fields: wpd._send(UnsupportedDriver(), cmd, fields), STATUS, "read", b"")

    def test_wia_native_ownership(self):
        names = ["mask", "Canon", "EOS 700D", "相机", r"USB\VID_04A9&PID_3272"]
        class Storage:
            def call(driver, i, signature, count, specs, values):
                self.assertEqual([x.id_or_name for x in specs], [2, 3, 4, 7, 16])
                for value, name in zip(values, names):
                    value.vt = 8
                    value.ptr = com.aut.SysAllocString(name)
        with com.apartment():
            self.assertEqual(wia._names(Storage()), names)

    def test_wia_short_or_oversize(self):
        for size in [29, 30 + 16385]:
            class Extras:
                def call(driver, idx, spec, code, request, n, buf, cap, got):
                    C.cast(got, com.PTR(com.U32))[0] = size
            with self.assertRaises(t.WpdError):
                wia._escape(Extras(), STATUS, "read", b"")

    def test_wia_packed_data(self):
        for phase, args, blob in [("read", STATUS, b""), ("write", UPLOAD, b"ABCDEF"), ("none", CLEAR, b"")]:
            out = b"\0\xde\xad" if phase == "read" else b""
            class FakeExtras:
                def call(driver, idx, spec, code, request, n, buf, cap, got):
                    self.assertEqual((idx, code, n), (4, 0x100, 38+len(blob)))
                    self.assertEqual(request[:10], b"\x97\x99"+bytes(8))
                    self.assertEqual(list(struct.unpack_from("<5I", request, 10)), args)
                    self.assertEqual(struct.unpack_from("<II", request, 30),
                                     (5, {"read":3, "write":4, "none":5}[phase]))
                    self.assertEqual(request[38:], blob)
                    answer = b"\x01\x20"+bytes(28)+out
                    self.assertGreaterEqual(cap, len(answer))
                    C.memmove(buf, answer, len(answer))
                    C.cast(got, com.PTR(com.U32))[0] = len(answer)
            self.assertEqual(wia._escape(FakeExtras(), args, phase, blob), (0x2001, [0]*5, out))


class SessionTests(unittest.TestCase):
    def test_stalled_process_is_discarded(self):
        # Substitute an isolated inert script. No driver is involved.
        launch = subprocess.Popen
        def idle(*args, **opts):
            return launch([sys.executable, "-I", "-B", "-c", "import time;time.sleep(10)"], **opts)
        with patch.object(public.subprocess, "Popen", idle):
            w = public._Worker(0.1)
            with self.assertRaisesRegex(t.WpdError, "超时"):
                w.call("exchange", payload="a" * 24000)
            self.assertIsNotNone(w.proc.poll())
            self.assertTrue(w.closed)
            with self.assertRaises(t.WpdError):
                w.call("list")

    def test_session_persistent(self):
        launch = subprocess.Popen
        loop = """
import json,sys
for line in sys.stdin:
 r=json.loads(line)
 if r["op"]=="open":
  print('{"result":true}',flush=True)
 elif r["op"]=="close":
  print('{"result":true}',flush=True)
  break
 else:
  print(json.dumps({"result":{"params":r["args"],"code":8193,"payload":r["payload"]}}),flush=True)
"""
        def simulated(*args, **opts):
            return launch([sys.executable, "-I", "-B", "-c", loop], **opts)
        with patch.object(public.subprocess, "Popen", simulated):
            with public.WpdDevice("simulated") as dev:
                for _ in range(5):
                    data = bytes(range(256)) * 64
                    params = [4, len(data), 0, len(data), 0xffffffff]
                    self.assertEqual(dev.exchange(params, "write", data), (0x2001, params, data))
            with self.assertRaises(t.WpdError):
                dev.exchange(STATUS, "read")


if __name__ == "__main__":
    unittest.main()
