"""Recover concentric F parents from radially spaced connected marks."""
from collections import Counter
from dataclasses import dataclass
import math

import cv2
import numpy as np

from compare import error, features
from group_geometry import CAMERA, projected_svg, world
from scene import prop


@dataclass(frozen=True)
class Band:
    count: int
    distance: float
    phase: float
    radius: float
    orientation: float
    sides: int
    ink: str


def turns(points):
    return np.arctan2(points[:, 0], points[:, 1]) / math.tau


def harmonic(angles, repeats):
    return np.mean(np.exp(1j * math.tau * repeats * angles))


def wrapped(value, interval=1):
    return (value + interval / 2) % interval - interval / 2


def read_band(ids, labels, pixels, centers, stats, xy, camera=CAMERA):
    n = len(ids)
    angles = turns(xy[ids])
    phase = harmonic(angles, n)
    gaps = np.diff(np.r_[np.sort(angles), min(angles) + 1])
    if abs(phase) < .93 or np.max(np.abs(gaps*n - 1)) > .22:
        return None
    distances = np.linalg.norm(xy[ids], axis=1)
    if np.ptp(distances) > .03:
        return None
    area, contours, colors = [], [], []
    for i, angle in zip(ids, angles, strict=True):
        x, y, w, h, size = stats[i]
        if min(w, h) < 4 or max(w, h) > 30:
            return None
        mask = (labels[y:y+h, x:x+w] == i).astype(np.uint8)
        outline, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        polygon = cv2.approxPolyDP(outline[0], max(.65, .12 * max(w, h)), True)[:, 0]
        offsets = world(polygon + (x, y), camera) - world(centers[[i]], camera)
        contours.append((len(polygon), turns(offsets) - angle))
        pixel_x, pixel_y = world(centers[i] + np.array([[1, 0], [0, 1]]), camera) - world(centers[[i]], camera)
        area.append(size * abs(np.linalg.det([pixel_x, pixel_y])))
        colors.append(np.percentile(pixels[y:y+h, x:x+w][mask != 0], 85, axis=0))
    counts = Counter(sides for sides, _ in contours)
    sides = next((k for k in (3, 4) if counts[k] >= math.ceil(.65 * n)), 0)
    orientation = 0
    unit_area = math.pi
    if sides:
        offsets = np.concatenate([offsets for k, offsets in contours if k == sides])
        direction = harmonic(offsets, sides)
        if abs(direction) >= .7:
            orientation = np.angle(direction) / (math.tau * sides)
            unit_area = .5 * sides * math.sin(math.tau / sides)
        else:
            sides = 0
    radius = math.sqrt(float(np.median(area)) / unit_area)
    ink = ''.join(prop(axis, round(float(value) / 255, 2), default=1)
                  for axis, value in zip('rgb', np.median(colors, axis=0)))
    return Band(n, float(np.median(distances)), np.angle(phase) / (math.tau * n),
                radius, orientation, sides, ink)


def separate_touching(mask):
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    core = cv2.erode(mask, kernel)
    count, components, stats, centers = cv2.connectedComponentsWithStats(core)
    if count <= 1:
        return components, stats, centers
    distance, nearest = cv2.distanceTransformWithLabels(1-core, cv2.DIST_L2, 5,
                                                        labelType=cv2.DIST_LABEL_CCOMP)
    lookup = np.zeros(nearest.max()+1, dtype=np.int32)
    lookup[nearest[core != 0]] = components[core != 0]
    # Give each source pixel back to its nearest surviving core.
    labels = np.where((mask != 0) & (distance <= 2.4), lookup[nearest], 0)
    y, x = np.nonzero(labels)
    ids = labels[y, x]
    left, top, right, bottom = (np.full(count, value) for value in (mask.shape[1], mask.shape[0], -1, -1))
    np.minimum.at(left, ids, x)
    np.minimum.at(top, ids, y)
    np.maximum.at(right, ids, x)
    np.maximum.at(bottom, ids, y)
    stats = np.column_stack((left, top, right-left+1, bottom-top+1,
                             np.bincount(ids, minlength=count)))
    return labels, stats, centers


def detect_bands(pixels, labels, stats, centers, ids=None, minimum_groups=2, camera=CAMERA):
    if ids is None:
        ids = [i for i in range(1, len(stats)) if stats[i, 4] >= 9]
    if not minimum_groups*8 <= len(ids) <= 120:
        return None
    xy = np.zeros_like(centers)
    xy[ids] = world(centers[ids], camera)
    center = np.mean(xy[ids], axis=0)
    xy[ids] -= center
    radii = np.linalg.norm(xy[ids], axis=1)
    order = np.argsort(radii)
    bands = np.split(np.asarray(ids)[order], np.flatnonzero(np.diff(radii[order]) > .042) + 1)
    if not minimum_groups*2 <= len(bands) <= 6 or any(not 4 <= len(band) <= 24 for band in bands):
        return None
    groups = {}
    for ids in bands:
        band = read_band(ids, labels, pixels, centers, stats, xy, camera)
        if band is None:
            return None
        groups.setdefault(band.count, []).append(band)
    if not minimum_groups <= len(groups) <= 3 or any(len(bands) < 2 for bands in groups.values()):
        return None
    return center, tuple(groups.values())


def detect(target):
    pixels = np.asarray(target)
    mask = (pixels.max(axis=2) > 100).astype(np.uint8)
    _, labels, stats, centers = cv2.connectedComponentsWithStats(mask)
    return detect_bands(pixels, labels, stats, centers) or detect_bands(pixels, *separate_touching(mask))


def form(center, groups, scale, shift, name='orb'):
    parents = []
    for i, bands in enumerate(groups, 1):
        first = bands[0]
        phase = first.phase + shift
        children = []
        for j, band in enumerate(bands, 1):
            relative = wrapped(band.phase - first.phase, 1 / first.count)
            angle = math.tau * relative
            center_x = band.distance * math.sin(angle)
            center_y = band.distance * math.cos(angle)
            tilt = wrapped(band.orientation + relative, 1 / band.sides) if band.sides else 0
            children.append(f'mark{j}*-{band.sides or 24}' + prop('x', center_x) + prop('y', center_y) +
                            prop('u', band.radius * scale, default=1) +
                            prop('v', .5 + tilt if band.sides else 0, .5) + '*7a' + band.ink)
        parents.append(f'{name}{i}*-{first.count}' + prop('x', center[0]) + prop('y', center[1]) +
                       prop('v', phase + .5, .5) + '=' + '+'.join(children))
    return ','.join(parents)


TRIALS = ((1, 0), (.95, 0), (1.05, 0), (1, -.0015), (1, .0015), (.9, 0), (1.1, 0),
          (.95, -.0015), (.95, .0015), (1.05, -.0015), (1.05, .0015), (1, .003))


def fit(target, renderer, budget):
    detected = detect(target)
    if detected is None:
        return None
    center, groups = detected
    reference = features(target)
    best = None
    for scale, shift in TRIALS[:budget]:
        f = form(center, groups, scale, shift)
        image = renderer.render_f(f, CAMERA)
        score = (error(reference, image), len(f.encode('utf-8')))
        if best is None or score < best[0]:
            best = score, f, image, projected_svg(renderer)
    _, f, image, vectors = best
    metadata = [{'copies': group[0].count, 'children': len(group)} for group in groups]
    return f, image, metadata, vectors
