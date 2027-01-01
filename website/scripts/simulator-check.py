"""Serve the real template and static assets without requiring CAD release files."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from jinja2 import Environment, FileSystemLoader, select_autoescape


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


with TemporaryDirectory() as folder:
    root = Path(folder)
    (root / 'static').symlink_to(Path('static').resolve(), target_is_directory=True)
    board = Path('variants/full-size-pico/manufacturing/assembly-factory-front.png')
    drawing = root / 'files' / board
    drawing.parent.mkdir(parents=True)
    drawing.symlink_to((Path('..') / board).resolve())
    (root / 'simulator').mkdir()
    template = Environment(
        loader=FileSystemLoader('templates'), autoescape=select_autoescape()
    ).get_template('knowledge/simulator.html')
    (root / 'simulator/index.html').write_text(
        template.render(page_path='/simulator/', site_revision='test')
    )
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=folder)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            env = dict(os.environ, UI_BASE_URL=f'http://127.0.0.1:{server.server_port}')
            subprocess.run(
                [sys.executable, *(sys.argv[1:] or ['scripts/simulator-ui-check.py'])],
                env=env,
                check=True,
            )
        finally:
            server.shutdown()
