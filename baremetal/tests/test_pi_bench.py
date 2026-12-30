"""Off-device checks for the Pi bench runner."""

import hashlib
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

spec = importlib.util.spec_from_file_location(
    'pi_bench', Path(__file__).resolve().parents[1] / 'tools/pi_bench.py'
)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class PiBenchTest(TestCase):
    def test_ram_preflight(self):
        listing = 'DevNo=1 Vid=0x2207,Pid=0x110c,LocationID=1a Maskrom'
        with TemporaryDirectory() as folder:
            build = Path(folder)
            image = build / 'hello-download.bin'
            image.write_bytes(b'fixture')
            digest = hashlib.sha256(image.read_bytes()).hexdigest()
            manifest = {
                'usbSerial': bench.SERIAL,
                'features': 'full-pico-lcd',
                'files': {'build/hello-download.bin': digest},
            }
            (build / 'hello-manifest.json').write_text(json.dumps(manifest))
            self.assertEqual(bench.validate_ram(build, listing, '1a'), (image, digest))
            for bad in (
                '',
                listing + '\n' + listing,
                listing.replace('1a', '2a'),
                listing.replace('Maskrom', 'Loader'),
                listing.replace('110c', '0000'),
            ):
                with self.assertRaises(ValueError):
                    bench.validate_ram(build, bad, '1a')
            for profile in ('full-pico-lcd,native-ui', 'full-pico-autostart', 'app-autostart'):
                manifest['features'] = profile
                (build / 'hello-manifest.json').write_text(json.dumps(manifest))
                if profile == 'app-autostart':
                    with self.assertRaises(ValueError):
                        bench.validate_ram(build, listing, '1a')
                else:
                    self.assertEqual(bench.validate_ram(build, listing, '1a'), (image, digest))
            manifest['features'] = 'full-pico-lcd'
            (build / 'hello-manifest.json').write_text(json.dumps(manifest))
            image.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                bench.validate_ram(build, listing, '1a')

    def test_camera(self):
        path = Path('out.jpg')
        self.assertEqual(bench.camera_command(None, path)[0], 'rpicam-still')
        cmd = bench.camera_command('/dev/video0', path)
        self.assertIn('--stream-count=1', cmd)
        self.assertIn('--stream-to=out.jpg', cmd)
        with self.assertRaises(ValueError):
            bench.camera_command('/dev/sda', path)

    def test_bars(self):
        class Bars:
            width = 320
            height = 240
            colors = (
                (240, 10, 10),
                (10, 240, 10),
                (10, 10, 240),
                (240, 240, 10),
                (10, 240, 240),
                (240, 10, 240),
                (240, 240, 240),
                (126, 126, 126),
            )

            def crop(self, box):
                self.index = box[0] // 40
                return self

            def convert(self, mode):
                return self

            def resize(self, size):
                return self

            def getpixel(self, xy):
                return self.colors[self.index]

        bars = Bars()
        self.assertTrue(bench.check_bars(bars, (0, 0, 320, 240))[0])
        bars.colors = bars.colors[::-1]
        self.assertFalse(bench.check_bars(bars, (0, 0, 320, 240))[0])
        with self.assertRaises(ValueError):
            bench.check_bars(bars, (10, 0, 320, 240))
