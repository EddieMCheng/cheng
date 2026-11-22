"""Recover repeated outlined panels and their inlaid indicators."""
import math

import cv2
import numpy as np

from compare import MAX_ERROR, TOLERANCE, error, features
from group_geometry import world
from scene import Camera, prop

CAMERA = Camera(32, .031)
TRIALS = ((1, 1), (.985, 1), (1, .985), (1.015, 1), (1, 1.015), (.99, 1.01))


def panel_specs(target, centers_hint=None):
    pixels = np.asarray(target)
    mask = (pixels.max(axis=2) > 100).astype(np.uint8)
    _, labels, stats, centers = cv2.connectedComponentsWithStats(mask)
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:
        return None
    outlines = []
    for i, contour in enumerate(contours):
        if hierarchy[0, i, 3] < 0:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        if w < 50 or h < 14 or w < 1.65*h:
            continue
        cx, cy = x + (w-1)/2, y + (h-1)/2
        if centers_hint is not None and min(math.dist((cx,cy), hint) for hint in centers_hint) > 6:
            continue
        line = mask[round(cy)]
        left, right = x, x+w-1
        owner = labels[round(cy), left]
        if not owner or labels[round(cy), right] != owner:
            continue
        while left >= 0 and line[left]:
            left -= 1
        while right < len(line) and line[right]:
            right += 1
        stroke = ((x-left) + (right-(x+w-1))) / 2
        if not 3 <= stroke <= 30:
            continue
        inner = np.array([w-2, h-2], dtype=float) / 2
        outer = inner + stroke
        marks = []
        for j in range(1, len(stats)):
            if stats[j, 4] < 8 or j == owner:
                continue
            mx,my = centers[j]
            mw,mh = stats[j, 2:4]
            if abs(mx-cx)+mw/2 < inner[0] and abs(my-cy)+mh/2 < inner[1]:
                marks.append((mx-cx, my-cy, mw/2, mh/2, j))
        outlines.append((cx, cy, outer, inner, sorted(marks), owner))
    outlines.sort(key=lambda panel: panel[1])
    if not 2 <= len(outlines) <= 4 or (centers_hint is not None and len(outlines)!=len(centers_hint)):
        return None
    n = len(outlines)
    locations = np.array([(p[0],p[1]) for p in outlines])
    if np.ptp(locations[:,0]) > 4 or np.ptp(np.diff(locations[:,1])) > 4:
        return None
    outer, inner = (np.asarray([p[i] for p in outlines]) for i in (2,3))
    if np.max(np.ptp(outer,axis=0)) > 7 or np.max(np.ptp(inner,axis=0)) > 7:
        return None
    if not 1 <= len(outlines[0][4]) <= 3 or any(len(p[4]) != len(outlines[0][4]) for p in outlines):
        return None
    marks = np.asarray([[m[:4] for m in p[4]] for p in outlines])
    if np.max(np.ptp(marks,axis=0)) > 4:
        return None
    used = {p[5] for p in outlines} | {m[4] for p in outlines for m in p[4]}
    if any(i not in used and stats[i,4] >= 12 for i in range(1,len(stats))):
        return None
    colors = {i: np.percentile(pixels[labels == i], 90, axis=0) for i in used}
    rims = np.array([colors[p[5]] for p in outlines])
    leds = np.array([[colors[m[4]] for m in p[4]] for p in outlines])
    if np.max(np.ptp(rims, axis=0)) > 24 or np.max(np.ptp(leds, axis=0)) > 24:
        return None
    # The flat view preserves the common footprint across the two panel centers.
    points = world(locations, CAMERA)
    half_scale = 1/(128*CAMERA.vp*CAMERA.vu)
    return (n, points, np.median(outer,axis=0)*half_scale, np.median(inner,axis=0)*half_scale,
            np.median(marks,axis=0)*half_scale, np.median(rims,axis=0), np.median(leds,axis=0))


def rectangle(name, width, height, mode):
    tilt = math.acos(min(1, height/width))/math.tau
    return name+'*-4'+prop('u', math.sqrt(2)*width)+'*.125v±.5'+prop('w',tilt)+f'*{mode}a'


def ink(color):
    return ''.join(prop(axis, round(float(value)/255, 2), default=1)
                   for axis, value in zip('rgb', color))


def form(spec, outer_scale, inner_scale):
    n, xy, outer, inner, indicators, rim_color, led_colors = spec
    shift = (xy[-1]-xy[0])*n/(2*(n-1))
    base = xy[-1]-shift
    parent = f'bay*-{n}'+prop('x',base[0],shift[0])+prop('y',base[1],shift[1])+'*.25v'
    children = []
    for i,((x,y,w,h),color) in enumerate(zip(indicators,led_colors,strict=True),1):
        offset = prop('x',y)+prop('y',x)+ink(color)
        if w/h < 1.45:
            children.append(f'led{i}*-24'+offset+prop('u',math.sqrt(w*h))+'*0v±.5*7a')
        else:
            children.append(rectangle(f'led{i}',w,h,7)+offset)
    children.extend((rectangle('hole',*(inner*inner_scale),-7),
                     rectangle('rim',*(outer*outer_scale),7)+ink(rim_color)))
    return parent+'='+'+'.join(children)


def fit(target, renderer, budget, byte_limit=math.inf, centers_hint=None):
    spec = panel_specs(target, centers_hint)
    if not spec or budget < 1:
        return None
    reference = features(target)
    results = []
    for outer,inner in TRIALS[:budget]:
        f = form(spec,outer,inner)
        image = renderer.render_f(f,CAMERA)
        results.append((error(reference,image),len(f.encode('utf-8')),f,image))
    eligible = [r for r in results if r[0] <= MAX_ERROR and r[1] <= byte_limit]
    choices = eligible or results
    closest = min(r[0] for r in choices)
    _,_,f,image = min((r for r in choices if r[0] <= closest + TOLERANCE/4),
                      key=lambda r:(r[1],r[0]))
    n, _, _, _, indicators, _, _ = spec
    parents = [{'kind': 'outlined-panel', 'copies': n, 'children': len(indicators)+2}]
    return (f,image,parents,()),len(results),0
