"""Isolated Studio Link COM worker, using a private JSON pipe. No generic PTP CLI."""
import base64
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys


def _reply(**kwargs):
    print(json.dumps(kwargs, ensure_ascii=True), flush=True)


def _run():
    if os.name != "nt":
        raise RuntimeError("USB 联机需要 Windows 的 WPD 或 WIA 服务")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from transport import _com, _wpd, _wia
    backends = {"wpd": _wpd, "wia": _wia}
    exchange = None
    with ExitStack() as resources:
        resources.enter_context(_com.apartment())
        for raw in sys.stdin.buffer:
            if len(raw) > 65536:
                raise ValueError("USB 命令过长")
            request = json.loads(raw)
            cmd = request["op"]
            if cmd == "close":
                resources.close()
                _reply(result=True)
                return
            if cmd == "list" and exchange is None:
                result = backends[request["backend"]].devices()
            elif cmd == "open" and exchange is None:
                backend = backends[request["backend"]]
                exchange = resources.enter_context(backend.session(request["identity"]))
                result = True
            elif cmd == "exchange" and exchange:
                payload = base64.b64decode(request["payload"], validate=True)
                code, params, data = exchange(request["args"], request["phase"], payload)
                result = dict(code=code, params=params, payload=base64.b64encode(data).decode("ascii"))
            else:
                raise ValueError("USB 会话状态无效")
            _reply(result=result)


if __name__ == "__main__":
    try:
        _run()
    except Exception as error:
        _reply(error=str(error))
