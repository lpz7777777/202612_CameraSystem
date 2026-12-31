"""Studio Link · 700D S30.1 / S30.2 / S31 / S32 / S33 / S34 / S35 / S35.1

python -B -X utf8 studio-link/remote.py status
python -B -X utf8 studio-link/remote.py dash quick right down --out frames
python -B -X utf8 studio-link/remote.py front --out lcd.png
python -B -X utf8 studio-link/remote.py shot --confirm-shot

No arguments opens the desktop, disconnected. Commands are never retried.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import queue
import struct
import sys
import threading
import time
import zlib

import link_client as link
import review
from transport import enumerate_devices, WpdDevice

WIDTH, HEIGHT, BLOCK = 720, 480, 16384
TOTAL = WIDTH * HEIGHT
COMMAND = dict(dash=1, quick=2, left=3, right=4, up=5, down=6, menu=7, play=8, shot=9)
CHOICES = ("status", "front", "frame", *COMMAND)
TITLES = dict(status="状态", front="机身屏幕", frame="上次离屏画面", dash="仪表", review="读取最近 JPEG", canon="佳能单拍",
              quick="快捷", left="左", right="右", up="上", down="下",
              menu="魔灯菜单", play="回放", shot="单拍")
require = link.guard


@dataclass
class Result:
    state: dict
    message: str
    png: bytes = b""
    source: str = ""
    palette: str = ""
    photo: review.Photo | None = None


def default_palette():
    """Conservative fallback for ML common colors (bmp.h) and neutral ramp."""
    colors = [(i, i, i) for i in range(256)]
    fixed = ["000000", "ffffff", "000000", "121212", "4c5058", "00ffff", "00bb64",
             "00ff00", "ff0000", "31adff", "7d70ef", "0000ff", "8f0809", "ef2478",
             "ff00ff", "ffff00", "94ca55", "9c6944", "ef6b28", "ff9814", "606060",
             "004927", "00924e", "a05f0d", "003c3c", "008080"]
    colors[:len(fixed)] = [tuple(bytes.fromhex(rgb)) for rgb in fixed]
    for i in range(42):
        colors[38+i] = (i*255//41,)*3
    return bytes(channel for rgb in colors for channel in rgb)


def camera_palette(raw):
    """700D DIGIC V. Match ML imgconv.c Rec.709, compositing over black."""
    require(len(raw) == 1024, "调色板长度不完整。")
    colors = bytearray()
    opaque = 0
    for v, u, y, alpha in struct.iter_unpack("<bbBB", raw):
        if (v, u, y, alpha) == (0, 0, 255, 0):
            y = 0
        elif alpha < 2:
            y, u, v = y//2, int(u/2), int(v/2)
        else:
            opaque += 1
        rgb = y + ((1608*v) >> 10), y + ((-191*u) >> 10) + ((-478*v) >> 10), y + ((1900*u) >> 10)
        colors.extend(min(255, max(0, c)) for c in rgb)
    if opaque < 24 or len(set(colors)) < 8:
        return default_palette()
    return bytes(colors)


def indexed_png(pixels, colors):
    """An indexed PNG keeps every overlay index. No imaging package needed."""
    require(len(pixels) == TOTAL and len(colors) == 768, "截图数据长度不符。")
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))
    rows = b"".join(b"\0" + pixels[i:i+WIDTH] for i in range(0, TOTAL, WIDTH))
    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 3, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"PLTE", colors)
            + chunk(b"IDAT", zlib.compress(rows, 4)) + chunk(b"IEND", b""))


def snapshot(session, item):
    require(type(item) is int and (item == 0 or 2 <= item <= 0xffffffff), "离屏画面编号无效。")
    pixels = bytearray()
    for offset in range(0, TOTAL, BLOCK):
        n = min(BLOCK, TOTAL-offset)
        block = session.call(6, item, offset, n)
        require(isinstance(block, bytes) and len(block) == n, "截图分块不完整，已丢弃。")
        pixels.extend(block)
    # Fetch last so even a failed palette transfer leaves the pixels usable.
    try:
        colors = camera_palette(session.call(6, 1, 0, 1024))
        source = "近似配色" if colors == default_palette() else "机身基色"
    except (RuntimeError, OSError, ValueError, TypeError, struct.error):
        colors, source = default_palette(), "近似配色"
    return indexed_png(bytes(pixels), colors), source


def permitted(s):
    return (s.get("build") in ("S30.1","S30.2","S31","S32","S33","S34","S35","S35.1","S36","S36.1","S37","S37.1","S38","S38.1","S39") and bool(s.get("token"))
            and s.get("write") == 1 and s.get("lab") in (1, 2, 3))


def dispatch(session, state, name):
    """Send exactly once. Subsequent requests read status only."""
    seq = state.get("lab_seq")
    require(type(seq) is int and 0 <= seq < 0x7ffffffe, "无有效指令序号。")
    require(state.get("lab_result") != 1, "上一条指令仍在处理，未发送。")
    session.call(7, 11 if name=="d5" else 10 if name=="canon" else COMMAND[name], seq, 0)
    until = time.monotonic() + 5
    while time.monotonic() < until:
        time.sleep(.08)
        s = session.status()
        current = s.get("lab_seq")
        require(current in (seq, seq+1), "指令序号已改变，请刷新状态。")
        if current == seq or s.get("lab_result") in (0, 1):
            continue
        code = s.get("lab_result")
        require(code != 3, "相机拒绝了本次指令，请检查授权和机身状态。")
        require(code != 4, "机身渲染失败，请检查可用内存和机身状态。")
        require(code == 2, "机身返回未知执行结果。")
        return s
    raise RuntimeError("未确认机身执行结果，请先核对状态。未自动重发。")


def handoff(session,previous,probe=False):
    """Consume the S31 one-shot or acquire a fresh Test+ sequence. Never releases the shutter."""
    if previous.get("build") not in ("S31","S32","S33","S34","S35","S35.1","S36","S36.1","S37","S37.1","S38","S38.1","S39"):return None
    require(review.can_capture(dict(previous,authorized=bool(previous.get("token")))),"机身未准备好，未申请快门。")
    require(not probe or (previous.get("build") in ("S32","S33","S34","S35","S35.1","S36","S36.1","S37","S37.1","S38","S38.1","S39") and previous["lab"]==3),"此采样需要 S32/S33/S34/S35/S35.1/S36/S36.1/S37/S37.1/S38/S38.1/S39 和 Test+。")
    result=dispatch(session,previous,"d5" if probe else "canon")
    require(result.get("token")==previous["token"] and result.get("file")==previous["file"] and
            result.get("build")==previous["build"] and result.get("film")==previous.get("film") and not review.low_headroom(result) and
            not result.get("paused",1) and not result.get("io",1) and not result.get("queued",1) and
            not result.get("received",1) and result.get("write")==1 and
            (previous["lab"]!=3 or result.get("persistent")==1) and
            result.get("lab")== (3 if previous["lab"]==3 else 1) and not result.get("busy",1) and
            result.get("locked")==95 and not result.get("screen",1) and not result.get("error",1) and
            result.get("battery",0)>=2 and result.get("uptime_ms",0)>=previous["uptime_ms"],
            "交接时机身状态改变，未拍摄。")
    return result["token"],result["lab_seq"],result["file"],time.monotonic()


def observe(session, before, state, name):
    """A delivered key event does not establish playback or picture capture."""
    key = {"menu":"menu", "play":"playback", "shot":"file"}[name]
    until = time.monotonic() + (2.5 if name == "shot" else 1.2)
    changed = False
    while True:
        changed = key in state and key in before and state[key] != before[key]
        if changed or time.monotonic() >= until:
            break
        time.sleep(.15)
        state = session.status()
    outcome = f"观察到 {key} 从 {before[key]} 变为 {state[key]}" if changed else f"尚未观察到 {key} 变化"
    return state, f"{TITLES[name]}指令已发送，{outcome}。"


def execute(session, name, confirm_shot=False):
    require(name in CHOICES, "未知操作。")
    require(name != "shot" or confirm_shot is True, "单拍需要明确确认。")
    s = session.status()
    msg = "已连接，画面功能待授权。" if not permitted(s) else "已连接，机身已授权。"
    if name != "status":
        require(permitted(s), "需 S30.1 及以上，在相机上开启 Upload 和「USB 调试」的 Panel 权限。")
        if name == "shot":
            require(s["lab"] == 2, "相机尚未授权本次单拍。")
            require(not review.host_used(s),"本次开机已使用佳能试拍，未触发快门。")
            require(s.get("screen")==1 and not s.get("locked"),"机身按键已锁定，未发送魔灯快门。")
        if name in COMMAND:
            before = s
            s = dispatch(session, before, name)
            if COMMAND[name] >= 7:
                s, msg = observe(session, before, s, name)
        if name in ("front", "frame") or 1 <= COMMAND.get(name, 0) <= 6:
            item = 0 if name == "front" else s.get("lab_frame")
            if name in ("dash", "quick", "frame") or (name != "front" and not s.get("menu")):
                require(type(item) is int and item >= 2, "尚无可读离屏帧，请先选择仪表或快捷。")
            if item == 0 and name != "front":
                time.sleep(.18)  # an actual menu key queues a separate redraw
            png, palette = snapshot(session, item)
            source = f"离屏帧 {item}" if item else "机身前屏"
            return Result(link.public_result({"status":s})["status"], f"{source} · {palette}", png, source, palette)
    return Result(link.public_result({"status":s})["status"], msg)


@contextmanager
def connection(backend):
    devices = enumerate_devices(timeout=8, backend=backend)
    require(len(devices) == 1, "请只连接一台 700D，确认开机并退出其他相机程序。")
    with WpdDevice(devices[0]["id"], timeout=15) as dev:
        yield link.Session(dev)


def save_png(path, png):
    require(path.suffix.lower() == ".png", "文件名需以 .png 结尾。")
    require(not path.exists(), f"文件已存在，请另选名称。{path}")
    link.persist(path.parent, path.name, png)
    return str(path.resolve())


def command_line(args):
    actions, output = args.actions, args.out
    require("shot" not in actions or (args.confirm_shot and actions == ["shot"]),
            "单拍必须单独执行，并附上 --confirm-shot。")
    require(len(actions) == 1 or all(a in ("dash","quick","left","right","up","down","front","frame")
                                      for a in actions), "仅支持连续导航和截图，其他操作请单独执行。")
    one_file = output is not None and output.suffix.lower() == ".png"
    require(not one_file or len(actions) == 1, "连续截图需要指定目录。")
    require(not one_file or not output.exists(), "文件已存在，请另选 PNG 名称。")
    with connection(args.backend) as session:
        for i, name in enumerate(actions, 1):
            result = execute(session, name, args.confirm_shot)
            record = {"action":name, "message":result.message, "status":result.state}
            if result.png:
                if not output:
                    output = link.folder("screens")
                path = output if one_file else output / f"{i:02d}-{name}-{datetime.now():%H%M%S-%f}.png"
                record["path"] = save_png(path, result.png)
            print(json.dumps(record,ensure_ascii=False), flush=True)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                  allow_abbrev=False)
    cli.add_argument("actions", nargs="*", metavar="action", help=" / ".join(CHOICES))
    cli.add_argument("--backend", choices=("wpd","wia"), default="wpd")
    cli.add_argument("--out", type=Path, help="PNG 文件或连续截图目录，默认存入 private/studio-link/screens")
    cli.add_argument("--confirm-shot", action="store_true", help="确认本次单拍，必须与 shot 单独使用")
    args = cli.parse_args(argv)
    if any(action not in CHOICES for action in args.actions):
        cli.error("可选操作为 " + " / ".join(CHOICES))
    if args.confirm_shot and args.actions != ["shot"]:
        cli.error("--confirm-shot 只能用于单次 shot")
    if not args.actions:
        return desktop(args.backend)
    try:
        command_line(args)
    except (RuntimeError, ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))


def service(backend, jobs, replies):
    """Only one USB owner. Release WPD before Canon, then verify the session."""
    try:
        photo=None
        captured=False
        while True:
            with connection(backend) as session:
                if captured:
                    after=session.status()
                    require(after.get("token")==previous["token"] and after["uptime_ms"]>=previous["uptime_ms"],
                            "拍摄后连接已改变，请检查照片。未重发。")
                    state=link.public_result({"status":after})["status"]
                    note=(f"佳能已触发单拍，编号 {number} → {after['file']}。请等显影完成，点刷新后查看最近 JPEG。"
                          if after.get("file") and after["file"]!=number else "佳能已收到请求，尚未观察到编号变化。请核对照片，不会重发。")
                    replies.put(Result(state,note))
                    captured=False
                elif photo is None:
                    replies.put(execute(session, "status"))
                else:
                    after=session.status()
                    require(after.get("token")==previous["token"] and review.require_idle(after)==number
                            and after["uptime_ms"]>=previous["uptime_ms"],
                            "连接期间机身或文件已改变，本次图片已丢弃。")
                    state=link.public_result({"status":after})["status"]
                    replies.put(Result(state,"滚轮缩放 · 拖动查看细节 · 双击切换全图与 100% · 保存 PNG 仅保存当前视图",
                                photo.png(),f"100CANON / IMG_{number:04d}.JPG","",photo))
                    photo=None
                for name, confirm in iter(jobs.get, None):
                    if name in ("review","canon"):
                        previous=session.status()
                        number=review.require_idle(previous)
                        if name=="canon":
                            require(confirm is True and review.can_capture(dict(previous,authorized=True)),
                                    "本次未获得佳能单拍许可。")
                            permit=handoff(session,previous)
                        break
                    replies.put(execute(session, name, confirm))
                else:
                    break
            if name=="canon":
                review.capture_once(previous,confirm,permit)
                captured=True
            else:
                photo=review.Photo(review.read_jpeg(number))
    except Exception as exc:
        replies.put(str(exc) or type(exc).__name__)
    else:
        replies.put(None)


BG, PANEL, INK = "#111317", "#1b1e23", "#0b0d10"
TEXT, DIM, LINE = "#f3f2ee", "#a9afb9", "#373c44"
GOLD, GREEN, ERROR = "#ffca69", "#75dcba", "#ff9588"


class Remote:
    """Tk only on the main thread. Nothing is sent or saved on startup."""
    def __init__(self, root, backend):
        import tkinter as tk
        self.tk, self.root, self.backend = tk, root, backend
        self.jobs, self.replies = queue.Queue(), queue.Queue()
        self.busy = self.connected = self.closing = False
        self.state, self.buttons, self.png, self.image = {}, {}, b"", None
        root.title("Studio Link   /   EOS 700D   ·   画面实验室")
        root.configure(bg=BG)
        root.resizable(False,False)
        root.protocol("WM_DELETE_WINDOW",self.close)
        shell = tk.Frame(root,bg=BG,padx=17,pady=11)
        shell.pack()
        head = tk.Frame(shell,bg=BG)
        head.pack(fill="x",pady=(0,11))
        self.label(head,"STUDIO",20,GOLD,True).pack(side="left")
        self.label(head," LINK",20,TEXT,True).pack(side="left")
        self.label(head,"   /   EOS 700D     画面实验室",15,DIM).pack(side="left")
        self.button(head,"connect","连接相机",self.toggle,GOLD).pack(side="right")
        self.button(head,"backend",backend.upper(),self.switch).pack(side="right",padx=8)
        self.indicator = self.label(head,"●  未连接",13,DIM)
        self.indicator.pack(side="right",padx=12)
        body = tk.Frame(shell,bg=BG)
        body.pack(fill="x")
        left = tk.Frame(body,bg=PANEL)
        left.pack(side="left",fill="y")
        top = tk.Frame(left,bg=PANEL)
        top.pack(fill="x",padx=14,pady=9)
        self.source = self.label(top,"等待画面",14,TEXT,True)
        self.source.pack(side="left")
        self.format_label=self.label(top,"720 × 480     /     BMP",12,DIM)
        self.format_label.pack(side="right")
        self.screen = tk.Canvas(left,width=WIDTH,height=HEIGHT,bg=INK,highlightthickness=0)
        self.screen.pack(padx=10)
        self.photo=None
        self.screen.bind("<MouseWheel>",lambda e:self.photo_event(e,"wheel"))
        self.screen.bind("<ButtonPress-1>",lambda e:self.photo_event(e,"press"))
        self.screen.bind("<Double-Button-1>",lambda e:self.photo_event(e,"double"))
        self.screen.bind("<B1-Motion>",lambda e:self.photo_event(e,"drag"))
        self.placeholder()
        bar = tk.Frame(left,bg=PANEL)
        bar.pack(fill="x",padx=10,pady=10)
        for name,title in [("front","机身前屏"),("frame","上次离屏帧"),("review","最近 JPEG")]:
            self.action(bar,name,title).pack(side="left",padx=(0,7))
        self.button(bar,"save","保存 PNG",self.save).pack(side="right")
        self.caption = self.label(bar,"",12,DIM)
        self.caption.pack(side="right",padx=12)
        right = tk.Frame(body,bg=PANEL,width=268,height=560)
        right.pack(side="right",fill="y",padx=(16,0))
        right.pack_propagate(False)
        controls = tk.Frame(right,bg=PANEL)
        controls.pack(fill="both",expand=True,padx=16,pady=12)
        status = tk.Frame(controls,bg=PANEL)
        status.pack(fill="x")
        self.mode = self.label(status,"机身状态",14,TEXT,True)
        self.mode.pack(side="left")
        self.action(status,"status","刷新").pack(side="right")
        self.readout = self.label(controls,"",13,DIM)
        self.readout.configure(justify="left",anchor="w")
        self.readout.pack(fill="x",pady=(6,2))
        self.section(controls,"离屏预览")
        self.row(controls,[("dash","拍摄仪表"),("quick","快捷菜单")])
        pad = tk.Frame(controls,bg=PANEL)
        pad.pack(fill="x",pady=(12,4))
        for i in range(3):
            pad.columnconfigure(i,weight=1,uniform="dir")
        for a,t,r,c in [("up","↑",0,1),("left","←",1,0),("right","→",1,2),("down","↓",2,1)]:
            self.action(pad,a,t).grid(row=r,column=c,sticky="ew",padx=2,pady=2)
            root.bind("<"+a.capitalize()+">",lambda _,a=a:self.request(a))
        self.pad_label = self.label(pad,"离屏",12,GOLD,True)
        self.pad_label.grid(row=1,column=1)
        self.section(controls,"机身按键")
        self.row(controls,[("menu","魔灯菜单"),("play","PLAY 回放")])
        self.action(controls,"shot","拍摄一张",GOLD).pack(fill="x",pady=(8,8))
        self.hint = self.label(controls,"",12,DIM)
        self.hint.configure(anchor="w",justify="left",wraplength=233)
        self.hint.pack(fill="x")
        footer = tk.Frame(shell,bg=BG,width=1024,height=36)
        footer.pack_propagate(False)
        footer.pack(fill="x",pady=(8,0))
        self.note = self.label(footer,"先在相机上选择 Upload，再将「USB 调试」设为 Panel。连接后可读取状态。",13,DIM)
        self.note.configure(anchor="w",justify="left",wraplength=1000)
        self.note.pack(fill="x")
        self.refresh()
        root.after(50,self.receive)

    def label(self,parent,text,size,color=TEXT,bold=False):
        return self.tk.Label(parent,text=text,bg=parent["bg"],fg=color,padx=0,pady=0,
                             font=("Microsoft YaHei UI",-size,"bold" if bold else "normal"))

    def button(self,parent,name,title,cmd,fill="#30353e"):
        accent = fill==GOLD
        b=self.tk.Button(parent,text=title,command=cmd,font=("Microsoft YaHei UI",-14,"bold"),
            bg=fill,fg=INK if accent else TEXT,activebackground="#ffdb94" if accent else "#48515f",
            activeforeground=INK if accent else TEXT,relief="flat",borderwidth=0,highlightthickness=0,
            disabledforeground="#7c838e",padx=12,pady=7)
        self.buttons[name]=(b,fill)
        return b

    def action(self,parent,name,title,fill="#30353e"):
        return self.button(parent,name,title,lambda:self.request(name),fill)

    def section(self,parent,title):
        self.tk.Frame(parent,bg=LINE,height=1).pack(fill="x",pady=(12,10))
        self.label(parent,title,14,TEXT,True).pack(anchor="w",pady=(0,8))

    def row(self,parent,items):
        row=self.tk.Frame(parent,bg=PANEL)
        row.pack(fill="x")
        for col,(a,t) in enumerate(items):
            row.columnconfigure(col,weight=1,uniform="a")
            self.action(row,a,t).grid(column=col,row=0,sticky="ew",padx=(6,0) if col else 0)

    def placeholder(self):
        c=self.screen
        c.delete("all")
        for x,y in ((32,32),(688,32),(688,448),(32,448)):
            c.create_line(x+(23 if x<360 else -23),y,x,y,x,y+(23 if y<240 else -23),fill=LINE,width=2)
        c.create_line(322,184,342,184,349,174,371,174,378,184,398,184,398,228,322,228,322,184,
                      fill=GOLD,width=2,joinstyle="round")
        c.create_oval(346,191,374,219,outline=GOLD,width=2)
        c.create_oval(383,191,387,195,fill=GOLD,outline="")
        c.create_text(360,269,text="EOS 700D",font=("Segoe UI",-23,"bold"),fill=TEXT)
        c.create_text(360,305,text="连接后选择拍摄仪表、快捷菜单或机身前屏",font=("Microsoft YaHei UI",-14),fill=DIM)

    def refresh(self):
        s = self.state
        has = self.connected and s.get("authorized") and s.get("write")==1 and s.get("build") in ("S30.1","S30.2","S31","S32","S33","S34","S35","S35.1","S36","S36.1","S37","S37.1","S38","S38.1","S39")
        lab = s.get("lab",0) if has else 0
        allow = lab in (1,2,3) and s.get("lab_result")!=1
        mode = {1:"Panel",2:"Shot ×1",3:"Test+ 长期"}.get(lab,"未授权")
        spent=lab==2 and review.host_used(s)
        if spent:
            mode="本机已试拍"
        self.mode.configure(text=mode if self.connected else "机身状态",fg=GOLD if lab else TEXT)
        self.indicator.configure(text=f"●  {s.get('build','')}  已连接" if self.connected else "●  未连接",
                                 fg=GREEN if self.connected else DIM)
        self.buttons["connect"][0].configure(text="断开连接" if self.connected else "连接相机")
        self.pad_label.configure(text="机身菜单" if s.get("menu") else "离屏")
        if self.connected:
            lock="锁定" if s.get("locked") else "正常"
            lcd="亮" if s.get("screen") else "暗"
            text=f"屏幕 {lcd}    按键 {lock}    队列 {s.get('queued','—')}\n照片编号 {s.get('file','—')}     指令 {s.get('lab_seq','—')}"
        else:
            text="USB  ·  等待连接\n照片编号  —      指令  —"
        if self.connected and s.get("build") in ("S33","S34","S35","S35.1","S36","S36.1","S37","S37.1","S38","S38.1","S39") and type(s.get("small")) is int:
            text=f"屏幕 {lcd}   按键 {lock}   队列 {s.get('queued','—')}\n照片 {s.get('file','—')}   小堆 {s['small']/1024:.1f} KiB"
        self.readout.configure(text=text)
        if not allow:
            tip="需要 S30.1 及以上、Upload 和「USB 调试」授权。"
        elif lab in (2,3) and review.low_headroom(s):
            tip="小堆不足 17 KiB，已暂停试拍。等显影和写卡完成后正常重启。"
        elif lab==3 and s.get("build") in ("S33","S34","S35","S35.1","S36","S36.1","S37","S37.1","S38","S38.1","S39") and s.get('small',0)<review.SHOT_RESERVE+3072:
            tip="小堆余量偏低。请等显影和写卡完成，正常重启后再继续试拍。"
        elif lab==3:
            tip="Test+ 已保存。按机身第 8 行 SET 可撤销。每次请求只拍一张。"
        elif spent:
            tip="本次试拍已用。显影后点刷新，再点最近 JPEG。"
        elif s.get("locked") or not s.get("screen"):
            tip="锁键时可看离屏预览或最近 JPEG。"
        elif s.get("menu"):
            tip="方向键将操作机身菜单。"
        else:
            tip="单拍需在机身选择 Shot ×1，发送一次后失效。"
        self.hint.configure(text=tip)
        physical = bool(s.get("screen") and not s.get("locked"))
        official = allow and not physical and lab in (2,3) and review.can_capture(s)
        self.buttons["shot"][0].configure(text="佳能单拍" if not physical and lab in (2,3) else "拍摄一张")
        enabled = dict(connect=True,backend=not self.connected,status=self.connected,save=bool(self.png),
                       review=allow and s.get("build") in ("S30.2","S31","S32","S33","S34","S35","S35.1","S36","S36.1","S37","S37.1","S38","S38.1","S39") and not s.get("busy",1)
                              and s.get("state") in (0,3) and not any(s.get(k) for k in ("queued","menu","playback","received"))
                              and bool(s.get("file")),
                       front=allow and s.get("screen"),frame=allow and (s.get("lab_frame") or 0)>=2,
                       dash=allow and not s.get("menu"),quick=allow and not s.get("menu"),
                       menu=allow and physical,play=allow and physical and not s.get("menu"),
                       shot=not spent and (official or (allow and lab==2 and physical and not s.get("menu") and not s.get("playback"))))
        for key,(button,fill) in self.buttons.items():
            on = enabled.get(key,allow) and not self.busy and not self.closing
            button.configure(state="normal" if on else "disabled",cursor="hand2" if on else "",
                             bg=fill if on else "#252930")

    def switch(self):
        self.backend = "wia" if self.backend=="wpd" else "wpd"
        self.buttons["backend"][0].configure(text=self.backend.upper())

    def pending(self,text):
        self.busy=True
        self.note.configure(text=text,fg=GOLD)
        self.refresh()

    def toggle(self):
        if self.busy:
            return
        if self.connected:
            self.pending("正在断开 USB 会话…")
            self.jobs.put(None)
        else:
            self.pending("正在读取机身状态…")
            threading.Thread(target=service,args=(self.backend,self.jobs,self.replies),daemon=True).start()

    def request(self,name):
        if self.busy or self.closing or str(self.buttons[name][0]["state"])!="normal":
            return
        confirmed=False
        if name=="shot":
            from tkinter import messagebox
            if self.state.get("locked"):
                name="canon"
            text=("将通过佳能接口拍摄一张并写入卡。请确认相机固定、镜头朝向安全、闪光灯收好、反光镜预升关闭。"
                  if name=="canon" else "这会触发一次真实快门，照片会写入相机卡。")
            confirmed=messagebox.askyesno("确认实机拍摄",text+"\n现在拍摄一张吗？",
                                         parent=self.root,default="no")
            if not confirmed:
                return
        self.pending(f"正在处理 · {TITLES[name]}…")
        self.jobs.put((name,confirmed))

    def receive(self):
        try:
            reply=self.replies.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy=False
            self.connected=isinstance(reply,Result)
            self.state=reply.state if self.connected else {}
            if self.connected:
                self.note.configure(text=reply.message,fg=TEXT)
                if reply.png:
                    self.photo=reply.photo
                    self.format_label.configure(text=(f"{self.photo.width} × {self.photo.height}    /    JPEG"
                                                     if self.photo else "720 × 480     /     BMP"))
                    self.screen.configure(cursor="hand2" if self.photo else "")
                    self.png=reply.png
                    self.source.configure(text=reply.source)
                    self.caption.configure(text=f"{reply.palette}    {datetime.now():%H:%M:%S}")
                    self.image=self.tk.PhotoImage(master=self.root,data=self.png,format="png")
                    self.screen.delete("all")
                    self.screen.create_image(0,0,image=self.image,anchor="nw")
                    if self.photo:
                        self.caption.configure(text="适合窗口")
            else:
                self.note.configure(text=reply or "USB 会话已关闭，机身授权仍由相机管理。",fg=ERROR if reply else DIM)
                if self.png:
                    self.source.configure(text="上次截图  ·  已断开")
            self.refresh()
            if self.closing:
                if not self.connected:
                    self.root.destroy()
                    return
                self.toggle()
        self.root.after(50,self.receive)

    def photo_event(self,event,action):
        p=self.photo
        if p is None or self.busy or self.closing:
            return
        if action=="press":
            p.anchor=(event.x,event.y)
            return
        if action=="drag":
            p.drag(event.x,event.y)
        else:
            step=(20 if p.scale<1 else -20) if action=="double" else (1 if event.delta>0 else -1)
            p.zoom(event.x,event.y,step)
        self.png=p.png()
        self.caption.configure(text="适合窗口" if p.scale<=p.minimum+1e-6 else f"{p.scale:.0%}")
        self.image.configure(data=self.png,format="png")

    def save(self):
        from tkinter import filedialog
        path=filedialog.asksaveasfilename(parent=self.root,title="另存截图",defaultextension=".png",
                    filetypes=[("PNG",".png")],initialfile=f"700D-{datetime.now():%Y%m%d-%H%M%S}.png")
        if path:
            try:
                self.note.configure(text="已保存 "+save_png(Path(path),self.png),fg=GREEN)
            except (OSError,RuntimeError) as exc:
                self.note.configure(text=str(exc),fg=ERROR)

    def close(self):
        self.closing=True
        if self.busy:
            self.note.configure(text="等待当前操作结束后关闭…",fg=GOLD)
        elif self.connected:
            self.toggle()
        else:
            self.root.destroy()


def desktop(backend):
    import tkinter as tk
    root=tk.Tk()
    Remote(root,backend)
    root.mainloop()


if __name__ == "__main__":
    main()
