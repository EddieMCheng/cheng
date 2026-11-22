"""Rank bounded hexagonal circle proposals from raster evidence."""
import math

import cv2
import numpy as np

from circle_orbits import HEX_SECTORS, Orbit, fit_lattice, ink, lattice_forms, sample

VERSION = 1
RANK_FEATURES = 16
CIRCLE_ANGLES = np.arange(32)*math.tau/32
CIRCLE_UNIT = np.stack((np.sin(CIRCLE_ANGLES), -np.cos(CIRCLE_ANGLES)), axis=-1)
PHASES = np.arange(32)*math.tau/(6*32)
RATIOS = (.82, .89, .96, 1., 1.05, 1.12, 1.19)
SCALES = (.86, .90, .93, .96, .985, 1.005, 1.025)


def hypotheses(pixels):
    gray = pixels.max(axis=2)
    light = gray > max(22, float(gray.max())*.23)
    yy, xx = np.nonzero(light)
    if not 410 <= len(xx) <= 32000:
        return None
    width, height = np.ptp(xx)+1, np.ptp(yy)+1
    if min(width, height) < 54 or not .78 <= width/height <= 1.28:
        return None

    center = np.array([(xx.min()+xx.max()+1)/2, (yy.min()+yy.max()+1)/2])
    extent = max(width, height)/2
    field = cv2.GaussianBlur(light.astype(np.float32), (0, 0), .75)
    smooth = cv2.GaussianBlur(light.astype(np.float32), (0, 0), 1.55)
    density = light.sum()/(width*height)
    records, features = [], []
    for order, sector in HEX_SECTORS.items():
        distances = np.repeat([d for d, _ in sector], 6)
        turns = np.repeat([t for _, t in sector], 6) + np.tile(np.arange(6)*math.tau/6, len(sector))
        turns = PHASES[:, None]+turns
        positions = distances[None, :, None]*np.stack((np.sin(turns), -np.cos(turns)), axis=-1)
        for ratio in RATIOS:
            for fraction in SCALES:
                pitch = extent*fraction/(order+ratio)
                radius = pitch*ratio
                origins = center+pitch*positions
                points = origins[:, :, None, :]+radius*CIRCLE_UNIT
                rows = points.reshape(-1, len(CIRCLE_UNIT), 2)
                support = sample(field, rows).reshape(len(PHASES), len(distances), -1)
                means = support.mean(axis=2)
                soft = sample(smooth, rows).reshape(support.shape).mean(axis=(1, 2))
                # Nearby arcs help distinguish thin strokes from solid coverage.
                inner = origins[:, :, None, :]+(radius-2.3)*CIRCLE_UNIT
                shoulder = sample(field, inner.reshape(rows.shape)).reshape(support.shape).mean(axis=(1, 2))
                outer = origins[:, :, None, :]+(radius+2.3)*CIRCLE_UNIT
                other = sample(field, outer.reshape(rows.shape)).reshape(support.shape).mean(axis=(1, 2))
                avg = means.mean(axis=1)
                low, mid, high = np.quantile(means, [.10, .5, .90], axis=1)
                hub = sample(field, (center+radius*CIRCLE_UNIT)[None]).mean()
                features.append(np.column_stack((avg, means.min(axis=1), low, mid, high,
                    soft, shoulder, other, avg-(shoulder+other)/2, means.std(axis=1),
                    np.full(len(PHASES), hub), np.full(len(PHASES), order-3),
                    np.full(len(PHASES), density), np.full(len(PHASES), fraction),
                    np.full(len(PHASES), ratio), np.full(len(PHASES), extent/128))))
                records.extend((order, pitch, radius, phase) for phase in PHASES)
    return center, extent, field, light, np.array(records), np.concatenate(features).astype(np.float32)


def heuristic(features):
    return .58*features[:, 0]+.32*features[:, 2]+.10*features[:, 10]


def load(path):
    with np.load(path, allow_pickle=False) as data:
        if int(data['version']) != VERSION:
            raise ValueError('Unsupported lattice checkpoint version')
        weights = [np.array(data[key], dtype=np.float32) for key in ('mean', 'std', 'w1', 'b1', 'w2', 'b2')]
    if [w.shape for w in weights] != [(RANK_FEATURES,), (RANK_FEATURES,), (24,RANK_FEATURES), (24,), (1,24), (1,)]:
        raise ValueError('Invalid lattice checkpoint shape')
    if not all(np.all(np.isfinite(w)) for w in weights) or np.any(weights[1] <= 0):
        raise ValueError('Invalid lattice checkpoint parameters')
    mean, std, w1, b1, w2, b2 = weights

    def rank(features):
        hidden = np.tanh(((features-mean)/std)@w1.T+b1)
        return (hidden@w2.T+b2).ravel()

    return rank


def ranked(records, scores, count=4):
    """Retain distinct poses so one noisy neighborhood cannot use every attempt."""
    used = []
    for i in np.argsort(-scores, kind='stable'):
        order, pitch, radius, phase = records[i]
        if any(order == o and abs(pitch-p) <= .95 and abs(radius-r) <= 1.4 and
               abs((phase-a+math.tau/12) % (math.tau/6)-math.tau/12) <= .043 for o,p,r,a in used):
            continue
        used.append(records[i])
        yield i
        if len(used) >= count:
            return


def layouts(pixels, scale, rank):
    problem = hypotheses(pixels)
    if problem is None:
        return
    center, extent, field, light, records, features = problem
    for index in ranked(records, rank(features)):
        order, pitch, radius, phase = records[index]
        seed = Orbit(6, pitch, radius, phase)
        plan = fit_lattice(field, light, center, seed, extent, orders=(int(order),))
        if plan is None:
            continue
        position, groups = plan
        colors = [ink(pixels, position, group, (-1, 0, 1)) for group in groups]
        yield from lattice_forms(position, groups, colors, scale)
        return
