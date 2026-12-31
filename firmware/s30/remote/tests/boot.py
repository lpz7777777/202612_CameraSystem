"""S30.1 permissions via simulated body controls on a disposable virtual SD.

Use WSL with the ARM toolchain on PATH. No USB device, PTP call, live card,
test firmware, memory writes or injected grant. Inspect the installed ELF's
own state and the saved configuration following normal simulated shutdown.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'emulation'))
import run
from s4_reboot import virtual_body, read_preferences
from s8_detect import dashboard


def check(value, message):
    if not value:
        raise RuntimeError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def symbols(pkg):
    names = {
        'sl_keep', 'sl_access', 'sl_epoch', 'sl_held', 'sl_set_key',
        'rs_lab', 'rs_cmd', 'rs_seq', 'rs_result', 'studio_lab_frame',
        'ML_CARD', 'SHOOTING_CARD', 'gui_state', 'icu_uilock',
    }
    addresses = {}
    listing = subprocess.check_output(['arm-none-eabi-nm', pkg / 'magiclantern'], text=True)
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] in names:
            check(fields[1].lower() in ('b', 'd'), 'Expected data symbol ' + fields[2])
            addresses[fields[2]] = int(fields[0], 16)
    check(addresses.keys() == names, f'Missing symbols {names - addresses.keys()}')
    return addresses


def boot(folder, out, addresses, report, number):
    args = [run.STUDIO_QEMU, '-M', '700D,firmware=boot=1',
            '-drive', 'if=sd,file=sd.img,format=raw',
            '-drive', 'if=ide,file=cf.img,format=raw,snapshot=on',
            '-serial', 'null', '-nic', 'none', '-monitor', 'stdio', '-display', 'none']
    with tempfile.TemporaryFile(dir=folder) as log, subprocess.Popen(
            args, cwd=folder, stdin=subprocess.PIPE, stderr=log,
            stdout=subprocess.DEVNULL) as proc:
        def key(code, delay=.55):
            run.press(proc, code, delay)

        def snap(name, keep, lab, home=False):
            for symbol, address in addresses.items():
                (folder / (symbol + '.raw')).unlink(missing_ok=True)
                run.send(proc, f'pmemsave 0x{address:x} 4 {symbol}.raw')
            # The monitor processes screendump after all preceding reads.
            image = run.frame(proc, folder)
            run.save_png(image, out / (name + '.png'))
            state = {}
            for symbol in addresses:
                data = (folder / (symbol + '.raw')).read_bytes()
                check(len(data) == 4, 'Short sample ' + symbol)
                state[symbol] = int.from_bytes(data, 'little')
            report['states'][name] = state
            print(name, state, flush=True)
            check(state['ML_CARD'] and state['ML_CARD'] == state['SHOOTING_CARD'], name)
            for symbol in ('sl_set_key', 'sl_held', 'rs_cmd', 'rs_seq', 'rs_result', 'studio_lab_frame'):
                check(state[symbol] == 0, f'{name} unexpected {symbol}')
            check(state['sl_keep'] == state['sl_access'] == keep, name + ' transfer permission')
            check(not keep or state['sl_epoch'], name + ' missing epoch')
            check(state['rs_lab'] == lab, name + ' lab permission')
            if home:
                check(dashboard(image), name + ' expected Studio dashboard')

        try:
            run.start_camera(proc, folder, log, False)
            time.sleep(2)
            active = 2 if number == 2 else 0
            snap(f'boot{number}', active, 0, home=True)
            if number in (1, 2):
                key('delete', 1.4)
                for _ in range(3):
                    key('left', .8)
                snap(f'debug{number}', active, 0)
                for _ in range(6):
                    key('down')
                snap(f'lab{number}', active, 0)
            if number == 1:
                key('spc', 1)
                snap('blocked-off', 0, 0)
                key('up')
                key('spc', 1)
                snap('remember-read', 1, 0)
                key('down')
                key('spc', 1)
                snap('blocked-read', 1, 0)
                key('up')
                key('spc', 1)
                snap('remember-upload', 2, 0)
                key('down')
                for turn in ('bracket_right', 'bracket_left'):
                    key(turn, .9)
                    snap('wheel-' + turn, 2, 0)
                for mode, label in ((1, 'panel'), (2, 'shot'), (0, 'off'),
                                    (1, 'panel-again'), (2, 'shot-again')):
                    key('spc', .95)
                    snap('lab-' + label, 2, mode)
                key('delete', 3)
                snap('home1', 2, 2, home=True)
            elif number == 2:
                key('spc', 1)
                snap('rearmed', 2, 1)
                key('up')
                key('spc', 1)
                snap('revoked', 0, 0)
                key('delete', 3)
                snap('home2', 0, 0, home=True)
            key('f10', .4)
            check(proc.wait(timeout=15) == 0, 'Unclean simulated shutdown')
        finally:
            if proc.poll() is None:
                proc.kill()


def main():
    libs = run.HOME / 'local/usr/lib/x86_64-linux-gnu'
    os.environ.update(LD_LIBRARY_PATH=f'{libs}:{libs}/pulseaudio',
                      QEMU_AUDIO_DRV='none', SDL_AUDIODRIVER='dummy')
    build = ROOT / 'build/700D.115-s30a'
    marker = Path.home() / 'ml700d-work/s30a.path'
    pkg = Path(marker.read_text().strip()) / 'platform/700D.115/build'
    binary = digest(build / 'autoexec.bin')
    check(binary == digest(pkg / 'zip/autoexec.bin'), 'Build differs from S30.1 ELF package')
    addresses = symbols(pkg)
    out = ROOT / 'private/organization/s30a-tests/boot' / binary[:12]
    out.mkdir(exist_ok=True, parents=True)
    run.HOME = out
    print('S30.1', binary, out, flush=True)
    report = {'autoexec': binary, 'elf': digest(pkg / 'magiclantern'),
              'states': {}, 'saved_usb_remember': [], 'passed': False}
    try:
        with virtual_body(build) as folder:
            for n in (1, 2, 3):
                boot(folder, out, addresses, report, n)
                config = read_preferences(folder)
                saved = int(config.get('studio.usb.remember', '0'))
                report['saved_usb_remember'].append(saved)
                check(saved == (2 if n == 1 else 0), f'Unexpected persisted grant after boot {n}')
        check(binary == digest(build / 'autoexec.bin'), 'Release changed during emulation')
        report['passed'] = True
    finally:
        (out / 'states.json').write_text(json.dumps(report, indent=2) + '\n')
    print('PASS three boots, blocked OFF and Read, physical SET only, remembered Upload, '
          'Shot x1 reset at boot, revocation clears both permissions. No PTP or capture.')


if __name__ == '__main__':
    main()
