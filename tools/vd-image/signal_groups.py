"""Fit two rows of repeated, two-child signal motifs from visible components."""
import cv2
import numpy as np

from compare import error, features
from group_geometry import CAMERA, projected_svg, world
from scene import prop
MARKER_OFFSET = .14
RECIPES = (
    ('top', ('beam*-4*.07u*.125v±.5*.193w*7a', 'pip*.14y*-24*.033u*0v±.5*7a')),
    ('low', ('fin*-3*.077u*.5v±.5*5a', 'light*-.14y*-12*.023u*0v±.5*3a')),
)
# Each trial perturbs one fitted row, keeping the two children attached.
TRIALS = (
    (0, 0, 1, 1), (0, 0, .95, 1), (0, 0, 1.05, 1),
    (0, .006, 1, 1), (0, -.006, 1, 1),
    (1, .006, 1, 1), (1, -.006, 1, 1),
    (1, 0, .94, 1), (1, 0, 1.06, 1),
    (0, 0, 1, .88), (0, 0, 1, 1.12), (1, 0, 1, .88),
)


def detect(target):
    pixels = np.asarray(target)
    mask = (pixels.max(axis=2) > 92).astype(np.uint8)
    count, labels, stats, centers = cv2.connectedComponentsWithStats(mask)
    ids = sorted((i for i in range(1, count) if stats[i, 4] >= 4), key=lambda i: centers[i, 1])
    if len(ids) < 12 or len(ids) > 36:
        return None
    gaps = np.diff(centers[ids, 1])
    split = int(np.argmax(gaps)) + 1
    if gaps[split - 1] < 20:
        return None

    rows = [read_row(parts, pixels, labels, centers, i) for i, parts in enumerate((ids[:split], ids[split:]))]
    return rows if all(rows) else None


def read_row(ids, pixels, labels, centers, i, camera=CAMERA):
    parts = sorted(ids, key=lambda j: centers[j, 1])
    n, remainder = divmod(len(parts), 2)
    if remainder or not 3 <= n <= 9:
        return None
    first = sorted(parts[:n], key=lambda j: centers[j, 0])
    second = sorted(parts[n:], key=lambda j: centers[j, 0])
    main, marker = (second, first) if i == 0 else (first, second)
    if np.max(np.abs(centers[main, 0] - centers[marker, 0])) > 7:
        return None
    main_xy, marker_xy = world(centers[main], camera), world(centers[marker], camera)
    phase = np.linspace(-1 + 2/n, 1, n)
    sx, x = np.polyfit(phase, marker_xy[:, 0], 1)
    if sx <= 0 or np.max(np.abs(marker_xy[:, 0] - (x + sx * phase))) > .022:
        return None
    offset = MARKER_OFFSET if i == 0 else -MARKER_OFFSET
    su, u = np.polyfit(phase, (marker_xy[:, 1] - main_xy[:, 1]) / offset, 1)
    if not .45 <= u <= 1.4 or abs(su) > .48 or u <= abs(su):
        return None
    y = np.mean(marker_xy[:, 1] - offset * (u + su * phase))
    peaks = [np.percentile(pixels[labels == j], 85, axis=0) for j in parts]
    ink = ''.join(prop(axis, round(float(value) / 255, 2), default=1)
                  for axis, value in zip('rgb', np.median(peaks, axis=0)))
    return n, x, sx, y, u, su, ink


def row_form(row, role, name=None, dy=0, scale=1, spread=1):
    n, x, sx, y, u, su, ink = row
    default_name, children = RECIPES[role]
    parent = f'{name or default_name}*-{n}' + prop('x', x, sx) + prop('y', y + dy)
    parent += prop('u', u*scale, su*spread, default=1) + ink
    return parent + '=' + '+'.join(children)


def fit(target, renderer, budget):
    rows = detect(target)
    if not rows:
        return None
    reference = features(target)
    best = None
    for row_index, dy, scale, spread in TRIALS[:budget]:
        f = ','.join(row_form(row, i, dy=dy, scale=scale, spread=spread)
                     if i == row_index else row_form(row, i) for i, row in enumerate(rows))
        rendered = renderer.render_f(f, CAMERA)
        score = error(reference, rendered), len(f.encode('utf-8'))
        if best is None or score < best[0]:
            best = score, f, rendered, projected_svg(renderer)
    _, f, rendered, vectors = best
    parents = [{'copies': row[0], 'children': 2} for row in rows]
    return f, rendered, parents, vectors
