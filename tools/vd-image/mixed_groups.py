"""Compose radial and row proposals with the parts neither fitter claimed."""
from dataclasses import dataclass
import math

import cv2
import numpy as np
from PIL import Image

from compare import MAX_ERROR, TOLERANCE, error, features
from group_geometry import projected_svg, world
from radial_groups import detect_bands, form, read_band
from scene import Camera, prop, serialize
from search import authored_position, baseline, make
from signal_groups import read_row, row_form

CAMERA = Camera(8, .125)


@dataclass(frozen=True)
class Proposal:
    ids: frozenset
    kind: str
    fit: tuple


def regions(ids, stats):
    """Propose contiguous regions on either side of whitespace gutters."""
    axes = []
    for axis in (0, 1):
        blocks = set()
        axes.append(blocks)
        for gutter in (7, 4):
            strips = []
            edge = -100
            for i in sorted(ids, key=lambda j: stats[j, axis]):
                start, length = stats[i, axis], stats[i, axis+2]
                if start - edge >= gutter:
                    strips.append([])
                    edge = start + length
                else:
                    edge = max(edge, start + length)
                strips[-1].append(i)
            if len(strips) > 12:
                continue
            for first in range(len(strips)):
                block = []
                for strip in strips[first:]:
                    block.extend(strip)
                    if len(block) >= 6:
                        blocks.add(frozenset(block))
    seen = {frozenset(ids)} | axes[0] | axes[1]
    for left in axes[0]:
        for right in axes[1]:
            intersection = left & right
            if len(intersection) >= 6:
                seen.add(intersection)
    return sorted(seen, key=lambda ids: (-len(ids), sorted(ids)))[:256]


def proposals(ids, pixels, labels, stats, centers):
    parts = []
    for region in regions(ids, stats):
        region = sorted(region)
        if len(region) >= 8:
            xy = world(centers[region], CAMERA)
            radii = np.linalg.norm(xy - xy.mean(axis=0), axis=1)
            # A mark near the common center belongs in the residual layer.
            orbit_ids = [i for i, r in zip(region, radii, strict=True) if r > .43 * np.median(radii)]
            radial = detect_bands(pixels, labels, stats, centers, orbit_ids, 1, CAMERA)
            if radial:
                parts.append(Proposal(frozenset(orbit_ids), 'radial', radial))
        if 6 <= len(region) <= 18 and len(region) % 2 == 0:
            ordered = sorted(region, key=lambda i: centers[i, 1])
            n = len(ordered)//2
            top, low = ordered[:n], ordered[n:]
            if max(np.ptp(centers[top, 1]), np.ptp(centers[low, 1])) > 6:
                continue
            # The bar or triangle is larger than its companion marker.
            role = int(np.median(stats[top, 4]) > np.median(stats[low, 4]))
            row = read_row(region, pixels, labels, centers, role, CAMERA)
            if row:
                parts.append(Proposal(frozenset(region), 'row', (row, role)))
    chosen = []
    used = set()
    for item in sorted(parts, key=lambda p: (-len(p.ids), p.kind, sorted(p.ids))):
        if item.ids.isdisjoint(used):
            chosen.append(item)
            used.update(item.ids)
    return chosen


def leftovers(ids, pixels, labels, stats, centers):
    forms, deferred = [], []
    centered = np.zeros_like(centers)
    for i in sorted(ids):
        glyph = read_band([i], labels, pixels, centers, stats, centered, CAMERA)
        x, y = world(centers[[i]], CAMERA)[0]
        position = prop('x', x) + prop('y', y)
        if glyph:
            spin = prop('v', .5 + glyph.orientation if glyph.sides else 0, .5)
            forms.append(f'part{i}=mark*-{glyph.sides or 24}' + position +
                         prop('u', glyph.radius, default=1) + spin + '*7a' + glyph.ink)
        elif stats[i, 4] <= 6:
            ink = ''.join(prop(ch, float(v)/255, default=1)
                          for ch, v in zip('rgb', pixels[labels == i].max(axis=0)))
            forms.append(f'part{i}=dot' + position + '*0u' + ink)
        else:
            deferred.append(i)
    count = len(forms)
    if deferred:
        mask = np.isin(labels, deferred)
        shapes = baseline(Image.fromarray(np.where(mask[:, :, None], pixels, 0)))
        remapped = []
        for s in shapes:
            a = authored_position(*world(np.asarray([[s.x, s.y]]), CAMERA)[0])
            if s.kind == 'line':
                b = authored_position(*world(np.asarray([[s.u, s.v]]), CAMERA)[0])
                remapped.append(make('line', *a, *b, color=(s.r, s.g, s.b)))
            else:
                radius = max(1, round(128*math.atan(s.u/128))) if s.u else 0
                remapped.append(make(s.kind, *a, radius, s.v, s.n, (s.r, s.g, s.b)))
        forms.append(serialize(remapped))
        count += len(remapped)
    return forms, count


# The last two trials let the renderer test whether rejecting a group improves the scene.
TRIALS = ((1, 0, 0, None), (.95, 0, 0, None), (1.05, 0, 0, None),
          (1, .0015, -.006, None), (1, 0, 0, 0), (1, 0, 0, -1))


def fit(target, renderer, budget, byte_limit=math.inf):
    pixels = np.asarray(target)
    _, labels, stats, centers = cv2.connectedComponentsWithStats((pixels.max(axis=2) > 100).astype(np.uint8))
    ids = [i for i in range(1, len(stats)) if stats[i, 4] >= 3]
    if budget < 1 or not 6 <= len(ids) <= 96:
        return None
    found = proposals([i for i in ids if stats[i, 4] >= 5], pixels, labels, stats, centers)
    if not found:
        return None
    reference = features(target)
    candidates, rendered_forms, residuals = [], set(), {}
    for scale, phase, dy, omit in TRIALS:
        if len(rendered_forms) == budget:
            break
        active = found if omit is None else [p for p in found if p is not found[omit]]
        if not active:
            continue
        used = frozenset().union(*(p.ids for p in active))
        if used not in residuals:
            residuals[used] = leftovers(set(ids) - used, pixels, labels, stats, centers)
        rest, standalone = residuals[used]
        forms, parents = [], []
        for i, proposal in enumerate(active, 1):
            if proposal.kind == 'radial':
                center, bands = proposal.fit
                forms.append(form(center, bands, scale, phase, name=f'arc{i}g'))
                parents.extend({'kind': 'radial', 'copies': group[0].count, 'children': len(group)}
                               for group in bands)
            else:
                row, role = proposal.fit
                forms.append(row_form(row, role, name=f'row{i}', dy=dy, scale=scale))
                parents.append({'kind': 'row', 'copies': row[0], 'children': 2})
        f = ','.join(forms + rest)
        if f in rendered_forms:
            continue
        rendered_forms.add(f)
        image = renderer.render_f(f, CAMERA)
        score = error(reference, image)
        size = len(f.encode('utf-8'))
        candidates.append((score, size, f, image, parents, projected_svg(renderer), standalone))
    viable = [row for row in candidates if row[0] <= MAX_ERROR and row[1] <= byte_limit]
    pool = viable or candidates
    closest = min(row[0] for row in pool)
    _, _, f, image, parents, vectors, standalone = min(
        (row for row in pool if row[0] <= closest + TOLERANCE),
        key=lambda row: (row[1], row[0]))
    return (f, image, parents, vectors), len(rendered_forms), standalone
