"""Studio 700D: strictly bounded operations and WpdMtpExtensions.h data phases."""
import re

OPCODE = 0x9997
MAX_BLOCK = 16 * 1024
MAX_UPLOAD = 4 * 1024 * 1024
USB_ID = re.compile(r"(?:^|[#\\])vid_04a9&pid_3272(?=[&#\\]|$)", re.I)
PHASE = {1: "read", 2: "read", 3: "read", 4: "write", 5: "none", 6: "read", 7: "none"}


class WpdError(RuntimeError):
    """No implicit retry, particularly after a write with uncertain completion."""


def validate(args, phase, data):
    if not (isinstance(args, (list, tuple)) and len(args) == 5 and
            all(type(n) is int and 0 <= n < (1 << 32) for n in args)):
        raise WpdError("须提供 5 个 uint32 参数")
    cmd, item, offset, size, token = args
    if cmd not in PHASE or PHASE[cmd] != phase:
        raise WpdError("不支持的 Studio 子命令或数据方向")
    if not isinstance(data, bytes) or len(data) > MAX_BLOCK or (phase != "write" and data):
        raise WpdError("无效的数据块")
    if cmd == 1 and any((item, offset, size, token)):
        raise WpdError("状态请求的保留字段必须为 0")
    if cmd != 1 and not token:
        raise WpdError("需先在机身启用 Studio USB，然后读取有效会话")
    if cmd == 2 and (offset or size):
        raise WpdError("文件信息请求不能指定数据区间")
    if cmd in (3, 4) and not (0 < size <= MAX_BLOCK and offset + size <= MAX_UPLOAD):
        raise WpdError("分块区间无效")
    if cmd == 4 and (size != len(data) or not offset + size <= item <= MAX_UPLOAD):
        raise WpdError("上传区间与包大小不一致")
    if cmd == 5 and any((item, offset, size)):
        raise WpdError("清空专用上传缓存请求的保留字段必须为 0")
    source = item in (0x81200538,0x81200539)
    if cmd == 6 and source and (offset % MAX_BLOCK or not 0 < size <= MAX_BLOCK or offset + size > 64*1024*1024):
        raise WpdError("原始备份区间无效")
    bound = 580608 if item == 0x81200541 else 409600 if 0x8120054e <= item <= 0x81200559 else 720*480
    if cmd == 6 and not source and (not 0 < size <= MAX_BLOCK or offset + size > bound or
                     (item == 1 and (offset != 0 or size != 1024))):
        raise WpdError("画面或色板区间无效")
    if cmd == 7 and (not 1 <= item <= 12 or size or offset > 0x7fffffff):
        raise WpdError("调试动作或序号无效")


# Command and property IDs from WpdMtpExtensions.h. Only a fixed Studio
# operation can reach EXECUTE. The driver owns the PTP session and transaction.
EXECUTE = {"none": 12, "read": 13, "write": 14}
READ, WRITE, END = 15, 16, 17
OP, ARGS, CODE, PARAMS = 1001, 1002, 1003, 1004
COOKIE, TOTAL, WANT, GOT, SEND, SENT, BLOCK, OPTIMAL = range(1006, 1014)


def _response(r, data=b""):
    code, params = r.get(CODE), r.get(PARAMS, [])
    if not (isinstance(code, int) and 0 < code <= 0xffff and len(params) <= 5):
        raise WpdError("缺少 PTP 响应或其参数无效")
    return code, params, data


def _receive(send, cookie, total, chunk):
    unknown = total == 0xffffffff
    if not unknown and not (isinstance(total, int) and 0 <= total <= MAX_BLOCK):
        raise WpdError("设备报告的传输长度缺失或超限")
    output = bytearray()
    while unknown or len(output) < total:
        # An unknown exact multiple may require a final, empty short read.
        want = min(chunk, MAX_BLOCK + 1 - len(output) if unknown else total - len(output))
        r = send(READ, {COOKIE: cookie, WANT: want, BLOCK: bytes(want)})
        got, buf = r.get(GOT), r.get(BLOCK, b"")
        if (got is None or not 0 <= got <= len(buf) <= want or
                len(output) + got > MAX_BLOCK):
            raise WpdError("WPD 读回长度与缓冲区不符")
        output.extend(buf[:got])
        if unknown and got < want:
            break
        if got == 0:
            raise WpdError("WPD 短读，数据未收完")
    return bytes(output)


def _transmit(send, cookie, data, chunk):
    pos = 0
    while pos < len(data):
        part = data[pos:pos + chunk]
        written = send(WRITE, {COOKIE: cookie, SEND: len(part), BLOCK: part}).get(SENT)
        if written is None or not 0 < written <= len(part):
            raise WpdError("WPD 写入长度无效，上传状态未知，请重新核对")
        # Advance only within this data phase. Never replay the PTP operation.
        pos += written


def transfer(send, args, phase, data):
    validate(args, phase, data)
    request = {OP: OPCODE, ARGS: args}
    if phase == "write":
        request[TOTAL] = len(data)
    start = send(EXECUTE[phase], request)
    if phase == "none":
        return _response(start)
    cookie = start.get(COOKIE)
    if not cookie:
        if CODE in start and start[CODE] != 0x2001:
            return _response(start)
        raise WpdError("驱动没有建立 WPD 数据通道")
    output = b""
    try:
        chunk = min(start.get(OPTIMAL) or MAX_BLOCK, MAX_BLOCK)
        if chunk <= 0:
            raise WpdError("WPD 分块大小无效")
        if phase == "read":
            output = _receive(send, cookie, start.get(TOTAL), chunk)
        else:
            _transmit(send, cookie, data, chunk)
    except Exception:
        # A transfer context must be closed even after a short chunk. This
        # cannot guarantee how many bytes reached the camera. Close session too.
        try:
            send(END, {COOKIE: cookie})
        except Exception:
            pass
        raise
    return _response(send(END, {COOKIE: cookie}), output)
