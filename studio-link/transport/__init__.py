"""Windows Studio Link USB transport. No camera I/O on import."""
import base64
import json
import math
from pathlib import Path
import queue
import subprocess
import sys
import threading

from ._wire import MAX_BLOCK, OPCODE, WpdError, validate

__all__ = ["enumerate_devices", "WpdDevice", "WpdError", "MAX_BLOCK", "OPCODE"]


class _Worker:
    """One isolated COM process per session. Never retry an interrupted operation."""
    def __init__(self, timeout):
        if not isinstance(timeout, (float, int)) or not math.isfinite(timeout) or timeout <= 0:
            raise WpdError("超时时间无效")
        self.timeout = timeout
        self.lock = threading.Lock()
        self.jobs = queue.Queue()
        self.responses = queue.Queue()
        self.closed = False
        try:
            self.proc = subprocess.Popen(
                [sys.executable, "-I", "-B", "-X", "utf8", "-u", str(Path(__file__).with_name("_worker.py"))],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as exc:
            raise WpdError(f"无法启动 USB 通信进程，{exc}") from exc
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()

    def _pump(self):
        # Bound the entire pipe transaction, even if a stalled driver stops
        # reading stdin before a 16 KiB request is completely written.
        try:
            with self.proc.stdin as target, self.proc.stdout as source:
                for item in iter(self.jobs.get, None):
                    target.write(json.dumps(item, ensure_ascii=True).encode("ascii") + b"\n")
                    target.flush()
                    line = source.readline(1024 * 1024)
                    if not line.endswith(b"\n"):
                        raise ValueError("通信进程未返回完整数据")
                    self.responses.put(json.loads(line))
        except Exception as exc:
            self.responses.put({"error": str(exc)})

    def stop(self):
        if self.closed:
            return
        self.closed = True
        self.jobs.put(None)
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=2)
        self.thread.join(1)

    def call(self, op, **fields):
        with self.lock:
            if self.closed:
                raise WpdError("USB 会话已关闭，请重新连接")
            self.jobs.put(dict(op=op, **fields))
            try:
                answer = self.responses.get(timeout=self.timeout)
            except queue.Empty as exc:
                self.stop()
                raise WpdError(f"USB {op} 超时，会话已中止。请核对相机状态后重新连接，不要直接重发") from exc
            except BaseException:
                # No outstanding reply may be mistaken for a later command.
                self.stop()
                raise
            if "error" in answer:
                self.stop()
                raise WpdError(answer["error"])
            return answer["result"]

    def close(self):
        if self.closed:
            return
        try:
            self.call("close")
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired as exc:
            raise WpdError("通信进程退出超时，请核对相机状态") from exc
        finally:
            self.stop()


def enumerate_devices(timeout=8, backend="wpd"):
    """Return only local EOS 700D WPD or WIA endpoints. Enumeration does not open a camera."""
    if backend not in ("wpd", "wia"):
        raise WpdError("请选择 wpd 或 wia")
    worker = _Worker(timeout)
    try:
        return worker.call("list", backend=backend)
    finally:
        worker.close()


class WpdDevice:
    """Persistent session. A wia: endpoint explicitly selects the WIA fallback."""
    def __init__(self, identity, timeout=15):
        if not isinstance(identity, str) or not identity or "\x00" in identity:
            raise WpdError("缺少设备 ID")
        self.identity = identity
        self.backend = "wia" if identity.startswith("wia:") else "wpd"
        self.timeout = timeout
        self._worker = None

    def __enter__(self):
        if self._worker:
            raise WpdError("会话已经打开")
        worker = _Worker(self.timeout)
        try:
            worker.call("open", backend=self.backend, identity=self.identity)
        except BaseException:
            worker.stop()
            raise
        self._worker = worker
        return self

    def exchange(self, args, phase="read", data=b""):
        validate(args, phase, data)
        if not self._worker:
            raise WpdError("请先用 with 打开设备")
        result = self._worker.call("exchange", args=args, phase=phase,
                                   payload=base64.b64encode(data).decode("ascii"))
        return result["code"], result["params"], base64.b64decode(result["payload"], validate=True)

    def close(self):
        if self._worker:
            worker, self._worker = self._worker, None
            worker.close()

    def __exit__(self, exc_type, exc, tb):
        try:
            self.close()
        except WpdError:
            if exc_type is None:
                raise
