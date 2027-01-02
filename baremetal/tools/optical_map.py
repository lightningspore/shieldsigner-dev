# SPDX-License-Identifier: MIT
"""Map the public bench grid and measure contrast under fixed manual exposure."""

import argparse
import ast
from itertools import permutations, product
import json
import math
from pathlib import Path
import re
import statistics
import subprocess

GRID = tuple(product(range(-2, 3), repeat=2))
CENTER = (384, 300)
PITCH = 120
LEVELS = (0, 24, 32, 40)
GATE = Path(__file__).resolve().parents[1] / 'micropython/optical_map_gate.py'


def target():
    # Six panel pixels per grid cell. The larger origin and one off-grid
    # satellite identify orientation independently of the panel's rotation.
    cells = [bytearray(b'0' * 100) for _ in range(100)]
    for a, b in GRID:
        radius = 5 if a == b == 0 else 4 if a == b == -2 else 3
        x, y = 50 + 20 * a, 50 + 20 * b
        for row in cells[y - radius : y + radius]:
            row[x - radius : x + radius] = b'1' * (2 * radius)
    for row in cells[40:44]:
        row[61:65] = b'1111'
    return '\n'.join(row.decode() for row in cells)


def prepare(request):
    import bench_fb

    if request['pattern'] == 'markers':
        locations = []
        dark, light = 0, 255
    elif request['pattern'] == 'uniform':
        dark = light = request['gray']
        locations = request['locations']
        if (
            type(light) is not int
            or light not in LEVELS
            or not isinstance(locations, list)
            or len(locations) != 49
            or any(
                type(x) is not int or type(y) is not int or not (6 <= x < 634 and 6 <= y < 474)
                for x, y in locations
            )
        ):
            raise ValueError('Field samples must fit the sensor plane')
    else:
        raise ValueError('Unknown bench pattern')
    return 'LOCATIONS=' + repr(locations) + '\n' + GATE.read_text(), bench_fb.sequence(
        target(), 6, -128, dark, light
    )


def read_result(serial):
    matches = re.findall(r'^@@OPTICAL_MAP (\[.*\])\r?$', serial, re.M)
    if (
        'Traceback (most recent call last)' in serial
        or len(matches) != 1
        or len(re.findall(r'^@@CONSOLE_DONE [a-f0-9]{24}\r?$', serial, re.M)) != 1
    ):
        raise ValueError('Incomplete optical measurement')
    rows = ast.literal_eval(matches[0])
    if (
        not isinstance(rows, list)
        or len(rows) > 50
        or any(len(row) != 3 or any(type(v) is not int for v in row) for row in rows)
    ):
        raise ValueError('Invalid optical measurements')
    return rows


def identify(dots):
    """Match the square lattice, rejecting clipped, ambiguous or mirrored patterns."""
    if not 12 <= len(dots) <= 50 or any(
        not (12 <= n <= 250 and 0 < x < 640 and 0 < y < 480) for n, x, y in dots
    ):
        raise ValueError('Not enough valid panel markers')
    weight, x, y = max(dots)
    origin = complex(x, y)
    dots = [(n / weight, complex(u, v)) for n, u, v in dots]
    satellites = [p for ratio, p in dots if 0.07 <= ratio < 0.22]
    regular = [p for ratio, p in dots if 0.22 <= ratio <= 0.67]
    candidates = []
    for p, q in permutations(regular, 2):
        a, b = p - origin, q - origin
        pitch = min(abs(a), abs(b))
        if (
            pitch < 30
            or max(abs(a), abs(b)) > 1.8 * pitch
            or (a.conjugate() * b).imag < 0.7 * abs(a) * abs(b)
        ):
            continue
        marker = origin + 0.65 * a - 0.4 * b
        if not any(abs(m - marker) < 0.15 * pitch for m in satellites):
            continue
        found = {(0, 0): origin}
        for i, j in GRID:
            if i or j:
                estimate = origin + i * a + j * b
                near = [m for m in regular if abs(m - estimate) < 0.24 * pitch]
                if len(near) == 1:
                    found[i, j] = near[0]
        if len(found) >= 12 and all((i, j) in found for i, j in product(range(-1, 2), repeat=2)):
            candidates.append(found)
    if len(candidates) != 1:
        raise ValueError('Could not uniquely identify the bench grid and orientation marker')
    return candidates[0]


def project(matrix, x, y):
    u, v = (x - CENTER[0]) / PITCH, (y - CENTER[1]) / PITCH
    a, b, d = [row[0] * u + row[1] * v + row[2] for row in matrix]
    if d <= 0.5 or not math.isfinite(d):
        raise ValueError('Invalid projection')
    return a / d, b / d


def clearance(matrix, modules, scale, x, y, swing=0):
    """Minimum distance in camera pixels to any edge at either panel position."""
    size = modules * scale
    left, top = (1024 - size) // 2 + x, (600 - size) // 2 + y
    if (
        modules <= 8
        or scale < 1
        or swing < 0
        or not swing <= left <= 1024 - size - swing
        or not 0 <= top <= 600 - size
    ):
        raise ValueError('Target outside panel')

    def margin(border):
        # Match bench_fb.render's integer placement, including odd-sized grids.
        endpoints = (border, size - 1 - border)
        gaps = []
        for shift, dx, dy in product((-swing, swing), endpoints, endpoints):
            u, v = project(matrix, left + shift + dx, top + dy)
            if not math.isfinite(u) or not math.isfinite(v):
                raise ValueError('Non-finite projection')
            gaps.append(min(u, v, 639 - u, 479 - v))
        return round(min(gaps), 2)

    return dict(active_clearance_px=margin(4 * scale), quiet_clearance_px=margin(0))


def fit(dots):
    import numpy as np

    marks = identify(dots)
    coeff, target_xy = [], []
    for (u, v), p in marks.items():
        x, y = p.real, p.imag
        coeff.extend(([u, v, 1, 0, 0, 0, -u * x, -v * x], [0, 0, 0, u, v, 1, -u * y, -v * y]))
        target_xy.extend((x, y))
    solution, _, rank, _ = np.linalg.lstsq(coeff, target_xy, rcond=None)
    matrix = np.append(solution, 1).reshape(3, 3).tolist()
    errors = [
        math.dist(project(matrix, CENTER[0] + PITCH * u, CENTER[1] + PITCH * v), (p.real, p.imag))
        for (u, v), p in marks.items()
    ]
    if rank != 8 or max(errors) > 12:
        raise ValueError('Camera fit exceeds the 12 pixel residual limit')
    return dict(
        matrix=matrix,
        markers=len(marks),
        rms_px=round(math.sqrt(statistics.mean(e * e for e in errors)), 2),
        max_error_px=round(max(errors), 2),
    )


def probe(command, **request):
    output = subprocess.run(
        command,
        input=json.dumps(request),
        text=True,
        stdout=subprocess.PIPE,
        timeout=45,
        check=True,
    )
    reply = json.loads(output.stdout)
    if reply['writes'] != 1 or reply['skipped']:
        raise ValueError('Display was not stable')
    return reply['result']


def measure(command):
    model = fit(probe(command, pattern='markers'))
    locations = [
        [round(v) for v in project(model['matrix'], x, y)]
        for y in range(120, 481, 60)
        for x in range(204, 565, 60)
    ]
    samples = {}
    for gray in LEVELS:
        rows = probe(command, pattern='uniform', gray=gray, locations=locations)
        if len(rows) != 49 or any(
            len(row) != 3 or any(not 0 <= v <= 255 for v in row) for row in rows
        ):
            raise ValueError('Invalid uniform panel measurement')
        samples[gray] = rows
    return dict(model=model, locations=locations, samples=samples)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner', nargs=argparse.REMAINDER, required=True)
    args = parser.parse_args()
    if not args.runner:
        parser.error('Supply the reserved bench command after --runner')
    print(json.dumps(measure(args.runner), indent=2))
