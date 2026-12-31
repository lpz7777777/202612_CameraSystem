"""Virtual 700D checks against two unmodified release builds. WSL only.

The monitor reads named ELF data symbols from a temporary guest. All grants,
revocations and update confirmations come from simulated camera keys.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "private/organization/s35-tests"
sys.path[:0] = [str(ROOT / "emulation"), str(ROOT / "studio-link")]
import run
import link_client
from s4_reboot import virtual_body, read_preferences
from s8_detect import dashboard


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check(ok, what):
    if not ok:
        raise RuntimeError(what)


class Release:
    def __init__(self, name):
        check(name in ("s34", "s35"), "Unexpected build")
        self.name = name
        self.build = ROOT / ("build/700D.115-" + name)
        tree = Path((Path.home() / ("ml700d-work/" + name + ".path")).read_text().strip())
        self.elf = tree / "platform/700D.115/build/magiclantern"
        self.table = {line[66:]:line[:64] for line in Path(str(self.build) + ".sha256").read_text().splitlines()}
        check(len(self.table) == 87, name + " manifest")
        self.core = self.table["autoexec.bin"]
        self.check()
        self.symbols = {}
        for line in subprocess.check_output(["arm-none-eabi-nm", "-S", self.elf], text=True).splitlines():
            fields = line.split()
            if len(fields) == 4 and fields[2] in "bBdD":
                self.symbols[fields[3]] = int(fields[0], 16),int(fields[1], 16)

    def check(self):
        for key, expected in self.table.items():
            check(digest(self.build/key) == expected, f"{self.name} release mismatch {key}")
        check(digest(self.elf.parent/"zip/autoexec.bin") == self.core, self.name+" ELF build mismatch")


@contextmanager
def report(kind, release):
    folder = OUTPUT / kind / release.core[:12]
    folder.mkdir(parents=True, exist_ok=True)
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
    run.HOME = Path("/dev/shm") if shutil.disk_usage("/dev/shm").free > 2**30 else folder
    data = dict(autoexec=release.core, elf=digest(release.elf), passed=False, states={})
    print(kind, release.core, folder, flush=True)
    try:
        yield folder, data
        release.check()
        data["passed"] = True
    finally:
        (folder/"states.json").write_text(json.dumps(data, indent=2)+"\n")


def image(folder):
    sd = folder/"sd.img"
    check(sd.is_file() and not sd.is_symlink() and folder.name.startswith("s4-body-")
          and folder.parent == run.HOME, "Expected a private virtual disk")
    with sd.open("rb") as f:
        start = int.from_bytes(f.read(512)[454:458], "little")*512
    return f"{sd}@@{start}"


def media(folder):
    files = subprocess.check_output([run.MCOPY.parent/"mdir", "-i", image(folder), "-b", "-/", "::"], text=True)
    return sorted(p for p in files.splitlines() if p.lower().endswith((".cr2",".jpg",".mov",".pnd",".jok")))


class Body:
    def __init__(self, folder, out, states, release, update):
        self.folder, self.out, self.states = folder, out, states
        names = ("sl_keep sl_access sl_set_key sl_epoch sl_held rs_lab rs_cmd rs_seq rs_result "
                 "studio_lab_frame ML_CARD SHOOTING_CARD gui_state icu_uilock ml_started "
                 "lab_head lab_tail lab_running lab_shooting studio_lab_state").split()
        if release.name in ("s34","s35"):
            names.append("rs_keep")
        if update:
            names.extend("sl_rx sl_total sl_code sl_state sl_complete".split())
        self.addresses = {n:release.symbols[n] for n in names}
        for n,(a,length) in self.addresses.items():
            check(a>0 and length == (32 if n=="sl_code" else 4), "Unexpected symbol "+n)
        self.row = 0

    def key(self, key, wait=.6):
        run.press(self.proc, key, wait)

    def debug(self, row):
        if self.row == 0:
            self.key("delete", 1.4)
            for _ in range(3):
                self.key("left", .85)
            self.row = 1
        check(row in (4,5,6,7,8), "Unexpected debug row")
        for _ in range(abs(row-self.row)):
            self.key("down" if row>self.row else "up")
        self.row = row

    def read(self):
        for key,(addr,n) in self.addresses.items():
            (self.folder/(key+".raw")).unlink(missing_ok=True)
            run.send(self.proc, f"pmemsave 0x{addr:x} {n} {key}.raw")
        frame = run.frame(self.proc, self.folder)
        state = {}
        for key,(_,n) in self.addresses.items():
            b = (self.folder/(key+".raw")).read_bytes()
            check(len(b)==n,"Short sample "+key)
            state[key] = int.from_bytes(b, "little") if n==4 else b.hex()
        return state,frame

    def snap(self, name, keep, lab=0, *, temporary=None, home=False, until=None):
        deadline = time.monotonic()+30
        while True:
            s,frame=self.read()
            if until is None or until(s) or time.monotonic()>=deadline:
                break
            time.sleep(.18)
        self.states[name]=s
        run.save_png(frame, self.out/(name+".png"))
        print(name,"remember",s["sl_keep"],"active",s["sl_access"],"lab",s["rs_lab"],
              "capture",s.get("rs_keep"),"installer",s.get("sl_state"),flush=True)
        check(until is None or until(s), (name,s))
        check(s["ml_started"] and s["ML_CARD"] and s["ML_CARD"]==s["SHOOTING_CARD"],name+" invalid boot")
        for k in ("sl_held","sl_set_key","rs_cmd","rs_seq","rs_result","studio_lab_frame",
                  "lab_head","lab_tail","lab_running","lab_shooting","studio_lab_state"):
            check(s[k]==0, (name,k,s[k]))
        check(s["sl_keep"]==keep and s["sl_access"]==(keep if temporary is None else temporary),
              (name,"transfer permission",s))
        check(not s["sl_access"] or s["sl_epoch"],name+" missing epoch")
        check(s["rs_lab"]==lab and s.get("rs_keep",0)==int(lab==3 or (name in ("checked","installed") and temporary==0)),(name,"capture permission",s))
        check(not home or dashboard(frame),name+" missing dashboard")
        return s

    def select(self, row, name, keep, lab=0, **kwargs):
        self.debug(row)
        self.key("spc", 1)
        return self.snap(name, keep, lab, **kwargs)


@contextmanager
def boot(folder, out, data, release, update=False):
    cmd = [run.STUDIO_QEMU, "-M", "700D,firmware=boot=1",
           "-drive", "if=sd,file=sd.img,format=raw",
           "-drive", "if=ide,file=cf.img,format=raw,snapshot=on",
           "-serial", "null", "-nic", "none", "-monitor", "stdio", "-display", "none"]
    b=Body(folder,out,data["states"],release,update)
    with tempfile.TemporaryFile(dir=folder) as log, subprocess.Popen(
            cmd,cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log) as proc:
        b.proc=proc
        try:
            run.start_camera(proc,folder,log,False)
            time.sleep(2.3)
            yield b
            b.key("f10",.4)
            check(proc.wait(timeout=16)==0, "Simulated shutdown")
        finally:
            if proc.poll() is None:
                proc.kill()


def grants(release):
    with report("boot",release) as (out,data), virtual_body(release.build) as folder:
        data["saved"]=[]
        original=media(folder)
        for n, (initial,lab,transfer,persistent) in enumerate(((0,0,2,0),(2,0,2,1),(2,3,0,0),(0,0,0,0)),1):
            with boot(folder,out,data,release) as b:
                b.snap(f"boot{n}",initial,lab,home=True)
                if n==1:
                    b.select(8,"blocked-off",0)
                    b.select(7,"blocked-panel",0)
                    b.select(4,"transient-read",0,temporary=1)
                    b.select(4,"transient-upload",0,temporary=2)
                    b.select(8,"blocked-transient",0,temporary=2)
                    b.select(4,"transient-off",0)
                    b.select(6,"remember-read",1)
                    b.select(7,"blocked-read-panel",1)
                    b.select(8,"blocked-read",1)
                    b.select(6,"remember-upload",2)
                    for row in (7,8):
                        b.debug(row)
                        for wheel in ("bracket_right","bracket_left"):
                            b.key(wheel,.85)
                            b.snap(f"row{row}-{wheel}",2)
                    for k,v in enumerate((1,2,0,1,2),1):
                        b.select(7,f"one-time-{k}",2,v)
                    b.key("delete",2.7)
                    b.snap("home-shot-x1",2,2,home=True)
                if n==2:
                    b.select(8,"enabled",2,3)
                    b.key("bracket_right",.9)
                    b.snap("leave-while-enabled",2,3)
                    b.key("bracket_left",.9)
                    b.snap("wheel-while-enabled",2,3)
                    b.select(8,"revoked-row8",2)
                    b.select(8,"enabled-again",2,3)
                    b.select(7,"revoked-row7",2)
                    b.select(8,"enabled-save",2,3)
                    b.key("delete",3)
                    b.snap("home-armed",2,3,home=True)
                if n==3:
                    time.sleep(4)
                    b.snap("idle-armed",2,3,home=True)
                    b.debug(8)
                    b.snap("armed-menu",2,3)
                    b.select(4,"revoked-row4",0)
                    b.select(6,"renew-read",1)
                    b.select(6,"renew-upload",2)
                    b.select(8,"renew-capture",2,3)
                    b.select(6,"revoked-row6",0)
                    b.key("delete",3)
                    b.snap("home-revoked",0,home=True)
            config=read_preferences(folder)
            saved={k:int(config.get("studio.usb."+k,"0")) for k in ("remember","capture")}
            data["saved"].append(saved)
            check(saved==dict(remember=transfer,capture=persistent),(n,saved))
            check(media(folder)==original, "Unrequested image or queue ticket")
        print("PASS four cold boots, temporary and persistent grants, all revocations, no remote command or photo")


def package(old, new):
    before,after = [link_client.local_release(r.build) for r in (old,new)]
    ids = {i for i in before if before[i]!=after[i]}
    check(len(before)==len(after)==37 and {1000,1001}<=ids, "Incomplete release")
    check(old.table.keys()==new.table.keys() and
          {key for key in old.table if old.table[key]!=new.table[key]}=={link_client.MAP[k] for k in ids},
          "Package must include every changed file")
    body=link_client.bundle(before,after,ids)
    check(link_client.check_bundle(body)==sorted(ids,reverse=True),"Package validation")
    return ids,body


def upgrade(release):
    old=Release("s34")
    ids,payload=package(old,release)
    code=payload[-32:].hex()
    with report("upgrade",release) as (out,data), virtual_body(old.build) as folder:
        data.update(previous=old.core,ids=sorted(ids,reverse=True),size=len(payload),
                    package=hashlib.sha256(payload).hexdigest(),confirmation=code[:12])
        print("Exact release package", len(payload), data["package"], code[:12],flush=True)
        def copy(source,dest):
            subprocess.run([run.MCOPY,"-i",image(folder),"-os",source,dest],check=True,stdin=subprocess.DEVNULL)
        original=media(folder)
        with boot(folder,out,data,old,update=True) as b:
            b.snap("initial",0,home=True)
            b.select(6,"read",1)
            b.select(6,"upload",2)
            b.select(8,"long-grant",2,3)
            b.key("delete",2.7)
            b.snap("old-home",2,3,home=True)
        check(read_preferences(folder).get("studio.usb.remember")=="2","Upload was not saved")

        # Simulate a fully received package surviving loss of volatile counters.
        # No emulated writes to the release executable, config or RAM.
        stage=folder/"LINK"
        stage.mkdir()
        (stage/"INBOX.PKG").write_bytes(payload)
        copy(stage,"::ML/")
        with boot(folder,out,data,old,update=True) as b:
            cold=b.snap("before-check",2,3,home=True)
            check(not any(cold[k] for k in ("sl_rx","sl_total","sl_state","sl_complete")),"Not a clean reboot")
            b.debug(5)
            b.snap("check-prompt",2,3)
            ready=b.select(5,"checked",2,temporary=0,until=lambda s:s["sl_state"] not in (0,1,2) and not s["sl_held"])
            check(ready["sl_state"]==3 and ready["sl_code"]==code and
                  ready["sl_rx"]==ready["sl_total"]==len(payload) and not ready["sl_complete"],"Recovery failed")
            restart=b.select(5,"installed",2,temporary=0,until=lambda s:s["sl_state"] not in (3,4) and not s["sl_held"])
            check(restart["sl_state"]==5 and restart["sl_complete"],"Installation failed")
        with boot(folder,out,data,release,update=True) as b:
            current=b.snap("new-home",2,3,home=True)
            check(not any(current[k] for k in ("sl_rx","sl_total","sl_state","sl_complete")),
                  "Inherited a transfer state")
            b.debug(8)
            b.snap("new-test-plus",2,3)
            b.key("delete",2.7)
        check(media(folder)==original,"Unrequested media")
        card=folder/"review"
        card.mkdir()
        copy("::ML",card)
        copy("::AUTOEXEC.BIN",card)
        files={f.relative_to(card).as_posix().lower():f for f in card.rglob("*") if f.is_file()}
        for key,h in release.table.items():
            check(digest(files[key.lower()])==h,"Wrong release file "+key)
        backs=[k for k in files if k.startswith("ml/link/u")]
        check(len(backs)==len(ids),"Unexpected count of backup files")
        for i in ids:
            matched=[k for k in backs if k.endswith(f"/o{i:04}.bin")]
            check(len(matched)==1 and digest(files[matched[0]])==old.table[link_client.MAP[i]],f"Bad backup {i}")
        check(files["ml/link/inbox.pkg"].read_bytes()==payload,"Package changed")
        data.update(verified=len(release.table),backups=len(backs))
        old.check()
        print("PASS exact S34 to S35 package, cold recheck, two SETs, boot, 87 files, backups, persistent Test+ intact")
