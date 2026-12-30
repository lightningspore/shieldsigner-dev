# SPDX-License-Identifier: MIT
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyserial==3.5", "pillow>=10", "qrcode>=8", "pygame-ce>=2.5"]
# ///
"""Linux HDMI and USB bench for the full-size Pico. No persistent flashing or card operations."""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / '.tools/rkdeveloptool/rkdeveloptool'
SERIAL = 'ss-pico-lcd'
PAYLOAD = 'ShieldSigner bench / public QR / 001'


def validate_ram(build, listing, location):
    if not re.fullmatch('[0-9a-fA-F]+', location):
        raise ValueError('Expected hexadecimal LocationID')
    pattern = r'DevNo=\d+\s+Vid=0x2207,Pid=0x110c,LocationID=([0-9a-fA-F]+)\s+Maskrom'
    lines = [x.strip() for x in listing.splitlines() if 'DevNo=' in x]
    match = re.fullmatch(pattern, lines[0]) if len(lines) == 1 else None
    if not match or int(match[1], 16) != int(location, 16):
        raise ValueError('Expected exactly one matching Maskrom device')
    manifest = json.loads((build / 'hello-manifest.json').read_text())
    image = build / 'hello-download.bin'
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    if (
        manifest['features']
        not in ('full-pico-lcd', 'full-pico-lcd,native-ui', 'full-pico-autostart')
        or manifest['usbSerial'] != SERIAL
        or manifest['files']['build/hello-download.bin'] != digest
    ):
        raise ValueError('Wrong firmware profile, serial or image digest')
    return image, digest


def ports():
    from serial.tools import list_ports

    return [
        p.device
        for p in list_ports.comports()
        if (p.vid, p.pid, p.serial_number) == (0x1209, 3, SERIAL)
    ]


def check_bars(image, box):
    # Sample centers of the eight stripes, avoiding the LCD border.
    x, y, w, h = box
    if min(x, y) < 0 or w < 80 or h < 20 or x + w > image.width or y + h > image.height:
        raise ValueError('Invalid LCD rectangle')
    colors = []
    for n in range(8):
        mid = x + (2 * n + 1) * w // 16
        patch = image.crop((mid - w // 40, y + h // 3, mid + w // 40, y + 2 * h // 3))
        colors.append(patch.convert('RGB').resize((1, 1)).getpixel((0, 0)))
    gray = lambda c: max(c) - min(c)
    ok = gray(colors[6]) < 55 and gray(colors[7]) < 55 and min(colors[6]) > max(colors[7]) + 18
    for c, mask in zip(colors[:6], (4, 2, 1, 6, 3, 5)):
        high = [v for i, v in enumerate(c) if mask & (4 >> i)]
        low = [v for i, v in enumerate(c) if not mask & (4 >> i)]
        ok = ok and min(high) > max(low) + 24
    return ok, colors


def verify_screen():
    # Read back the X desktop, not the source PNG. Never retain the screenshot.
    from io import BytesIO

    from PIL import ImageGrab

    display = os.environ.get('DISPLAY')
    if not display or not display.startswith(':'):
        raise ValueError('Use a local X11 DISPLAY for screen verification')
    with ImageGrab.grab(xdisplay=display) as frame:
        data = BytesIO()
        frame.save(data, format='PNG')
        decoded = subprocess.run(
            ['zbarimg', '--quiet', '--raw', '-'],
            input=data.getvalue(),
            capture_output=True,
            timeout=5,
            check=False,
        )
        if decoded.returncode or decoded.stdout.splitlines() != [PAYLOAD.encode()]:
            raise ValueError('Expected exactly the public QR payload in the X11 framebuffer')
        return {'source': 'X11 framebuffer', 'size': frame.size, 'matched': True}


def qr(folder, seconds, verify=False):
    import qrcode

    code = qrcode.QRCode(box_size=10, border=4)
    code.add_data(PAYLOAD)
    code.make(fit=True)
    path = folder / 'stimulus.png'
    code.make_image().save(path)
    if seconds:
        import pygame

        pygame.display.init()
        try:
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            modules = code.modules_count + 8
            side = modules * (min(screen.get_size()) // modules)
            tile = pygame.transform.scale(pygame.image.load(str(path)), (side, side))
            screen.fill('white')
            screen.blit(tile, tile.get_rect(center=screen.get_rect().center))
            pygame.display.flip()
            proof = None
            if verify:
                pygame.event.pump()
                time.sleep(0.35)
                proof = verify_screen()
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT or (
                        event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                    ):
                        return proof
                time.sleep(0.03)
            return proof
        finally:
            pygame.display.quit()


def camera_command(video, path):
    if video is None:
        return [
            'rpicam-still',
            '-n',
            '-t',
            '1600',
            '--width',
            '1280',
            '--height',
            '960',
            '-o',
            str(path),
        ]
    if not re.fullmatch(r'/dev/video[0-9]+', video):
        raise ValueError('Expected a V4L2 capture node such as /dev/video0')
    return [
        'v4l2-ctl',
        '-d',
        video,
        '--set-fmt-video=width=640,height=480,pixelformat=MJPG',
        '--stream-mmap',
        '--stream-skip=15',
        '--stream-count=1',
        f'--stream-to={path}',
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    modes.add_parser('probe')
    modes.add_parser('ram').add_argument('--location', required=True)
    stimulus = modes.add_parser('qr')
    stimulus.add_argument('--verify-screen', action='store_true')
    stimulus.add_argument('--seconds', type=int, default=0)
    for mode in ('photo', 'lcd'):
        camera = modes.add_parser(mode)
        camera.add_argument(
            '--video', help='V4L2 capture node, e.g. /dev/video0 (default Pi camera)'
        )
    modes.choices['lcd'].add_argument(
        '--box', type=int, nargs=4, required=True, metavar=('X', 'Y', 'W', 'H')
    )
    args = parser.parse_args()
    folder = (
        ROOT
        / 'logs/pi-bench'
        / datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    )
    folder.mkdir(parents=True)
    result = {'request': vars(args), 'completed': False}
    env = os.environ.copy()
    env.pop('RKDEVELOPTOOL_RAM_LOCATION', None)
    try:
        if args.mode in ('probe', 'ram'):
            result['consoles'] = ports()
            result['cameraTool'] = shutil.which('rpicam-still')
            result['v4l2Tool'] = shutil.which('v4l2-ctl')
            result['videoNodes'] = sorted(str(p) for p in Path('/dev').glob('video[0-9]*'))
            if TOOL.is_file():
                probe = subprocess.run(
                    [str(TOOL), 'ld'],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    env=env,
                )
                result['listing'] = probe.stdout
                result['probeExit'] = probe.returncode
            else:
                result['listing'] = 'Missing patched rkdeveloptool'
            if args.mode == 'ram':
                if (
                    result['consoles']
                    or result.get('probeExit') != 0
                    or b'RKDEVELOPTOOL_RAM_LOCATION' not in TOOL.read_bytes()
                ):
                    raise ValueError(
                        'Need patched loader, successful probe and no live target console'
                    )
                image, result['sha256'] = validate_ram(
                    ROOT / 'build', result['listing'], args.location
                )
                env['RKDEVELOPTOOL_RAM_LOCATION'] = args.location
                subprocess.run([str(TOOL), 'db', str(image)], env=env, check=True, timeout=35)
                for _ in range(120):
                    result['consoles'] = ports()
                    if len(result['consoles']) == 1:
                        break
                    time.sleep(0.5)
                else:
                    raise TimeoutError('Expected USB console did not appear')
        elif args.mode == 'qr':
            if not 0 <= args.seconds <= 600:
                raise ValueError('Use 0 through 600 seconds')
            result['payload'] = PAYLOAD
            if args.verify_screen and not args.seconds:
                raise ValueError('--verify-screen needs a positive display duration')
            result['readback'] = qr(folder, args.seconds, args.verify_screen)
        else:
            if args.mode == 'lcd':
                run = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / 'tools/usb_console.py'),
                        '--serial',
                        SERIAL,
                        str(ROOT / 'micropython/full_pico_lcd.py'),
                    ],
                    check=False,
                    capture_output=True,
                    timeout=50,
                )
                (folder / 'console.log').write_bytes(run.stdout + run.stderr)
                run.check_returncode()
                if b'\n@@FULL_PICO 320x240 bars submitted' not in run.stdout:
                    raise ValueError('Missing LCD completion message')
            path = folder / 'lcd.jpg'
            from PIL import Image

            subprocess.run(camera_command(args.video, path), check=True, timeout=15)
            with Image.open(path) as frame:
                frame.load()
                result['frameSize'] = frame.size
            if args.mode == 'lcd':
                with Image.open(path) as image:
                    passed, result['samples'] = check_bars(image, args.box)
                if not passed:
                    raise ValueError('Unexpected color bars. Inspect photo and LCD rectangle')
        result['completed'] = True
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        result['error'] = str(exc)
    finally:
        report = json.dumps(result, indent=2)
        (folder / 'result.json').write_text(report + '\n')
        print(report, folder, sep='\n')
    return 0 if result['completed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
