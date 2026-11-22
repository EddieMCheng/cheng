"""Fit equal-pitch orbits of stroked circles from a raster."""
from dataclasses import dataclass
from itertools import combinations
import math

import cv2
import numpy as np

from compare import hex_color,svg
from scene import number,prop

ANGLES=np.linspace(0,math.tau,96,endpoint=False)
UNIT=np.stack((np.sin(ANGLES),-np.cos(ANGLES)),axis=-1)
HEX_SECTORS = {
    order: tuple((math.hypot(q+r/2, math.sqrt(3)*r/2), math.atan2(math.sqrt(3)*r/2, q+r/2))
                 for q in range(1, order+1) for r in range(order+1-q))
    for order in (3, 4)
}


@dataclass(frozen=True)
class Orbit:
    copies: int
    distance: float
    radius: float
    phase: float

    def centers(self, center):
        turns=self.phase+np.arange(self.copies)*math.tau/self.copies
        return center+self.distance*np.stack((np.sin(turns),-np.cos(turns)),axis=-1)


def circle_points(centers,radius):
    return centers[:,None,:]+radius*UNIT


def sample(field,points):
    axes=points.astype(np.float32)-.5
    return cv2.remap(field,axes[...,0],axes[...,1],cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT)


def score(field,center,orbit):
    values=sample(field,circle_points(orbit.centers(center),orbit.radius))
    return float(.6*np.mean(values)+.4*np.min(np.mean(values,axis=1)))


def refine(field,center,orbit,move_center):
    copies=orbit.copies
    x,y=center
    best=(x,y,orbit.distance,orbit.radius,orbit.phase*orbit.distance)
    maximum=score(field,center,orbit)
    for step in (1.7,.8,.38):
        for axis in range(0 if move_center else 2,5):
            for delta in (-step,step):
                change=list(best)
                change[axis]+=delta
                cx,cy,distance,radius,phase=change
                if min(distance,radius)<9:
                    continue
                proposal=Orbit(copies,distance,radius,phase/distance)
                measured=score(field,np.array([cx,cy]),proposal)
                if measured>maximum:
                    best,maximum=tuple(change),measured
    x,y,distance,radius,phase=best
    return np.array([x,y]),Orbit(copies,distance,radius,phase/distance)


def coverage(center,orbit):
    mask=np.zeros((256,256),np.uint8)
    for x,y in orbit.centers(center):
        position=(round((x-.5)*16),round((y-.5)*16))
        cv2.circle(mask,position,round(orbit.radius*16),1,3,shift=4)
    return mask!=0


def overlaps(a,b):
    return a.copies==b.copies and abs(a.distance-b.distance)<4 and abs(a.radius-b.radius)<4


def fit_lattice(field, light, center, seed, extent, orders=(4, 3)):
    if seed.copies != 6 or not .16*extent < seed.radius < min(.33*extent, 39):
        return None

    def measure(params, sector):
        x, y, radius, pitch, phase = params
        center = np.array([x, y])
        orbits = [Orbit(6, pitch*size, radius, phase+angle) for size, angle in sector]
        points = np.concatenate([circle_points(orbit.centers(center), radius) for orbit in orbits])
        scores = sample(field, points).mean(axis=1)
        return .65*scores.mean()+.35*scores.min(), scores.min(), center, orbits

    for order in orders:
        sector = HEX_SECTORS[order]
        best = None
        for distance, angle in sector:
            pitch = seed.distance/distance
            if (abs(pitch-seed.radius) > max(3, .18*seed.radius)
                    or abs(order*pitch+seed.radius-extent) > max(11, .42*pitch)):
                continue
            params = (*center, seed.radius, pitch, seed.phase-angle)
            measured = measure(params, sector)
            for step in (1., .4, .16):
                for i in range(len(params)):
                    for sign in (-1., 1.):
                        trial = list(params)
                        trial[i] += sign*step/(order*pitch if i == 4 else 1)
                        fit = measure(trial, sector)
                        if fit[0] > measured[0]:
                            measured, params = fit, trial
            if best is None or measured[0] > best[0]:
                best = measured
        if best is None or best[0] < .65 or best[1] < .53:
            continue

        _, _, position, orbits = best
        radius, pitch = orbits[0].radius, orbits[0].distance
        hub = Orbit(1, 0, radius, 0)
        if score(field, position, hub) < .58:
            continue
        orbits.append(hub)
        # Two nearby rims need a visible dip between their radial peaks.
        radii = np.arange(order*pitch+radius-2, extent+2, .25)
        values = sample(field, position+radii[:, None, None]*UNIT).mean(axis=1) if len(radii) else ()
        peaks = [i for i in range(1, len(values)-1)
                 if values[i] > .55 and values[i] > values[i-1] and values[i] >= values[i+1]]
        rims = []
        for i in sorted(peaks, key=lambda i: values[i], reverse=True):
            if all(abs(radii[i]-radii[j]) >= 1.7 and
                   min(values[min(i,j):max(i,j)+1]) < .89*min(values[i], values[j]) for j in rims):
                rims.append(i)
            if len(rims) == 2:
                break
        orbits.extend(Orbit(1, 0, radii[i], 0) for i in sorted(rims))
        claimed = np.logical_or.reduce([coverage(position, orbit) for orbit in orbits])
        if np.count_nonzero(claimed & light) >= .85*np.count_nonzero(light):
            return position, orbits
    return None


def detect(pixels):
    gray=pixels.max(axis=2)
    light=gray>max(44,round(float(gray.max())*.22))
    y,x=np.nonzero(light)
    if not 600<=len(x)<=19200:
        return None
    width,height=np.ptp(x)+1,np.ptp(y)+1
    if min(width,height)<92 or not .81<width/height<1.23:
        return None
    center=np.array([(x.min()+x.max()+1)/2,(y.min()+y.max()+1)/2])
    field=cv2.GaussianBlur(light.astype(np.float32),(0,0),.75)
    image=cv2.GaussianBlur(gray,(5,5),.85)
    hough=cv2.HoughCircles(image,cv2.HOUGH_GRADIENT,1,13,param1=70,param2=17,
                           minRadius=12,maxRadius=int(min(width,height)*.35))
    if hough is None:
        return None
    coarse=[]
    for x0,y0,radius in hough[0,:48]:
        x0,y0=x0+.5-center[0],y0+.5-center[1]
        distance=math.hypot(x0,y0)
        if not 12<distance<105:
            continue
        angle=math.atan2(x0,-y0)
        for copies in (4,5,6,8,10,12):
            if 2*math.sin(math.pi/copies)*distance<12:
                continue
            peak=max((score(field,center,Orbit(copies,distance,radius+d,angle)),radius+d)
                     for d in (-2.,0.,2.))
            if peak[0]>.37:
                coarse.append((peak[0],Orbit(copies,distance,peak[1],angle)))
    if not coarse:
        return None
    coarse.sort(key=lambda pair:pair[0]*pair[1].copies**.35,reverse=True)
    shortlisted=[]
    for _,orbit in coarse:
        if not any(overlaps(orbit,other) for other in shortlisted):
            shortlisted.append(orbit)
        if len(shortlisted)==13:
            break
    center,first=refine(field,center,shortlisted[0],True)
    if score(field,center,first)<.49:
        return None
    extent = max(width, height)/2
    if lattice := fit_lattice(field, light, center, first, extent):
        return lattice
    # Intersections can make a larger spurious circle win the general orbit ranking.
    if .22*width*height < len(x) < .53*width*height:
        small = cv2.HoughCircles(image, cv2.HOUGH_GRADIENT, 1, 10, param1=70, param2=14,
                                 minRadius=int(.16*extent), maxRadius=min(40, int(.33*extent)))
        if small is not None:
            sixfold = []
            for x0, y0, radius in small[0, :48]:
                dx, dy = x0+.5-center[0], y0+.5-center[1]
                distance = math.hypot(dx, dy)
                if 12 < distance < 105:
                    orbit = Orbit(6, distance, radius, math.atan2(dx, -dy))
                    sixfold.append((score(field, center, orbit), orbit))
            seeds = [first] if first.copies == 6 else []
            for _, orbit in sorted(sixfold, key=lambda item: item[0], reverse=True):
                if any(overlaps(orbit, other) for other in seeds):
                    continue
                seeds.append(orbit)
                position, seed = refine(field, center, orbit, True)
                if lattice := fit_lattice(field, light, position, seed, extent):
                    return lattice
                if len(seeds) == 4:
                    break
    groups=[first]
    claimed=coverage(center,first)&light
    for coarse in shortlisted[1:]:
        _,orbit=refine(field,center,coarse,False)
        if score(field,center,orbit)<.48 or abs(orbit.radius-first.radius)>4:
            continue
        touched=coverage(center,orbit)&light
        if np.count_nonzero(touched&~claimed)<.55*np.count_nonzero(touched):
            continue
        groups.append(orbit)
        claimed|=touched
        if len(groups)==3:
            break
    radii=np.arange(11,max(width,height)*.521,.5)
    values=sample(field,center+radii[:,None,None]*UNIT).mean(axis=1)
    for i in np.argsort(values)[::-1]:
        if values[i]<.54:
            break
        if any(g.copies==1 and abs(radii[i]-g.radius)<3.2 for g in groups):
            continue
        orbit=Orbit(1,0.,float(radii[i]),0.)
        touched=coverage(center,orbit)&light
        novelty=.32 if values[i]>.7 else .53
        if np.count_nonzero(touched&~claimed)<novelty*np.count_nonzero(touched):
            continue
        groups.append(orbit)
        claimed|=touched
        if sum(g.copies==1 for g in groups)==3:
            break
    if np.count_nonzero(claimed)<.74*len(x):
        return None
    return center,groups


def ink(pixels,center,orbit,radial_offsets=(0,)):
    positions=orbit.centers(center)
    points=np.concatenate([circle_points(positions,orbit.radius+d) for d in radial_offsets])
    xy=np.clip(np.rint(points-.5),0,255).astype(int)
    colors=pixels[xy[...,1],xy[...,0]].reshape(-1,3)
    values=colors.max(axis=1)
    return tuple(np.rint(np.median(colors[values>=np.percentile(values,81)],axis=0)))


def share_midpoints(bands):
    alternatives = []
    for name, length, position, tint, form in bands:
        for (a, _, x0, tint0, _), (b, _, x1, tint1, _) in combinations(bands, 2):
            if name in (a, b) or tint != tint0 or tint != tint1:
                continue
            midpoint = tuple((p+q)/2 for p, q in zip(x0, x1))
            if math.dist(position, midpoint) > .006:
                continue
            morph = f'{a}.{b}*-{length}*.5d±0'
            saving = len(form.encode())-len(morph.encode())
            if saving > 0:
                alternatives.append((saving, name, a, b, morph))
    shared, anchors = {}, set()
    for _, name, a, b, morph in sorted(alternatives, reverse=True):
        if name not in anchors and not {name, a, b}.intersection(shared):
            shared[name] = morph
            anchors.update((a, b))
    # Define the endpoints first so the name resolver keeps their original aliases.
    return [form for name, _, _, _, form in bands if name not in shared] + list(shared.values())


def lattice_forms(center, groups, inks, scale):
    pitch, radius, phase = groups[0].distance, groups[0].radius, groups[0].phase
    phase_turn = (phase/math.tau+1/12) % (1/6)-1/12
    centered = [g for g in groups if g.copies == 1]
    number_of_bands = len(groups)-len(centered)
    order = round(max(g.distance for g in groups)/pitch)
    base_ink = np.maximum(1, np.median(inks[:number_of_bands], axis=0).round())
    metadata = [dict(kind='circle-orbit', copies=6, children=len(groups), layout='hex-lattice', order=order,
                     pitch=float(pitch), center=[float(value) for value in center],
                     strokes=[dict(radius=float(g.radius), offset=float(g.distance), turn=float(g.phase/math.tau),
                                   color=[int(value) for value in color]) for g, color in zip(groups, inks, strict=True)])]
    maximum = int(3950/(6*number_of_bands+sum(g.radius/radius for g in centered)))
    neutral = order == 4 and np.ptp(base_ink) <= 50 and min(base_ink) >= 160 and np.max(abs(inks-base_ink)) <= 12
    variants = [(1., .74, False, False),(.65, 1., False, False),(.85, .84, False, False),(1., .74, True, False)]
    variants += ([(1., .74, False, True),(.85, .84, False, True)] if neutral
                 else [(1., 1., False, False),(.75, .95, True, False)])
    for density, tone, refined, gray in variants:
        # Equal radius and pitch expose exact spacing such as 2.5y and a unit child radius.
        unit = pitch if not refined and abs(radius-pitch) < .85 else radius
        count = min(maximum, round(density*math.tau*radius))
        start = '-6Z' + prop('x', (center[0]-128)/scale) + prop('y', (128-center[1])/scale)
        rotation = '*v±.5' if abs(phase_turn) < .0005 else prop('v', phase_turn, .5)
        start += prop('u', unit/scale) + rotation
        start += (prop('a', base_ink.mean()*tone/255-1) if gray else
                  ''.join(prop(k, v*tone/255, default=1) for k, v in zip('rgb', base_ink, strict=True)))
        bands, rings = [], []
        for name, orbit, color in zip('ABCDEFGHIJKLM'[:len(groups)], groups, inks, strict=True):
            length = count
            if orbit.copies == 1:
                # Relatively prime lengths make the parent rotations interleave the rim samples.
                ideal = count*orbit.radius/radius/6
                length = min((n for n in range(max(5, int(ideal)-3), int(ideal)+5) if n % 6 in (1, 5)),
                             key=lambda n: abs(n-ideal))
            angle = (orbit.phase-phase+math.tau/12) % (math.tau/6)-math.tau/12
            x, y = math.sin(angle)*orbit.distance/unit, math.cos(angle)*orbit.distance/unit
            if gray:
                x = round(x, 2)
            size = 1 if orbit.copies > 1 or orbit is centered[0] else round(orbit.radius/unit, 2 if refined else 1)
            tint = ''
            if not gray and max(abs(np.asarray(color)-base_ink)) > 11:
                tint = ''.join(prop(k, v/b, default=1) for k, v, b in zip('rgb', color, base_ink, strict=True))
            child = f'-{length}{name}' + prop('u', size) + prop('x', x) + prop('y', y) + '*v±.5' + tint
            if orbit.copies > 1:
                bands.append((name, length, (x, y), tint, child))
            else:
                rings.append(child)
        children = share_midpoints(bands) + rings
        yield start + '=' + '+'.join(children), metadata


def lattice_point_styles(pixels, parent):
    """Estimate stroke width from samples clear of nearby circle crossings."""
    gray = pixels.max(axis=2).astype(np.float32)
    center = np.asarray(parent['center'])
    orbits = [Orbit(6, s['offset'], s['radius'], s['turn']*math.tau)
              for s in parent['strokes'] if s['offset']]
    positions = np.concatenate([orbit.centers(center) for orbit in orbits])
    radii = np.repeat([orbit.radius for orbit in orbits], 6)
    ridge = positions[:, None, :]+radii[:, None, None]*UNIT
    distances = np.abs(np.linalg.norm(ridge[:, :, None, :]-positions, axis=-1)-radii)
    indices = np.arange(len(positions))
    distances[indices, :, indices] = np.inf
    gap = distances.min(axis=2)
    offsets = np.linspace(-4, 4, 33)
    points = ridge[:, :, None, :]+offsets[:, None]*UNIT[:, None, :]
    profile = sample(gray, points.reshape(-1, len(offsets), 2)).reshape(points.shape[:3])
    peaks = profile.max(axis=2)
    peak = np.maximum(1, np.quantile(peaks, .90, axis=1))[:, None]
    clear = (gap >= 4.3) & (peaks > .55*peak)
    width = 1.5
    if np.count_nonzero(clear) >= 40:
        area = np.trapezoid(profile, offsets, axis=2)/peak
        width = float(np.median(area[clear]))
    if width >= 3:
        return (4, 2), (4, 1.45)
    if width >= 2.42:
        return (4, 1.45), (3.5, 1)
    if width >= 1.9:
        return (3.25, 1.5), (3, 1)
    if radii[0] < 14:
        return ((1.5, 0), (2.5, 1.25)) if width < 1.68 else ((1.75, 0), (3, 1.5))
    if width < 1.4:
        return (1.5, 0), (2.5, 1)
    return (1.75, 0), (2.75, 1.15)


def forms(center, groups, inks, scale):
    position = prop('x', (center[0]-128)/scale) + prop('y', (128-center[1])/scale)
    perimeter = sum(g.copies*g.radius*math.tau for g in groups)
    density_limit = 3820/perimeter
    layers = {}
    for orbit, color in zip(groups, inks, strict=True):
        layers.setdefault(orbit.copies, []).append((orbit, color))
    metadata = [dict(kind='circle-orbit' if n > 1 else 'concentric-ring', copies=n, children=len(parts),
                     center=[float(p) for p in center],
                     strokes=[dict(radius=float(g.radius), offset=float(g.distance), turn=float(g.phase/math.tau),
                                   color=[int(v) for v in color]) for g, color in parts])
                for n, parts in layers.items()]
    # VD adds overlapping points. Dim the denser candidates to retain the stroke hue.
    point_gain = min(.88, .76/min(1.3, density_limit))
    dense_gain = min(.88, .76/min(1.6, density_limit))
    variants = ((1, 1.3, 1), (3, .65, 1), (1, 1., 1),
                (1, 1.3, point_gain), (1, 1.6, dense_gain), (1, 1.6, 1))
    for mode, density, tone in variants:
        def rgb(color):
            return ''.join(prop(key, tone*value/255, default=1)
                           for key, value in zip('rgb', color, strict=True))

        parents = []
        for i, (n, parts) in enumerate(layers.items(), 1):
            parent = f'ring{i}' + (f'*-{n}' if n > 1 else '') + position
            phase = parts[0][0].phase
            common = max(np.ptp([color for _, color in parts], axis=0)) <= 4
            if n > 1:
                parent += prop('v', phase/math.tau + (.5/n if n % 2 else 0.), .5)
            if common:
                parent += rgb(parts[0][1])
            children = []
            for j, (orbit, color) in enumerate(parts, 1):
                count = max(3, int(orbit.radius*math.tau*min(density, density_limit)))
                # Equivalent offsets modulo one step share the same repeating parent.
                pitch = math.tau/n
                offset = (orbit.phase-phase+pitch/2) % pitch-pitch/2
                child = f'arc{j}*-{count}' + prop('u', orbit.radius/scale)
                child += prop('x', math.sin(offset)*orbit.distance/scale) + prop('y', math.cos(offset)*orbit.distance/scale)
                child += '*0v±.5' + prop('a', mode, default=1)
                children.append(child + ('' if common else rgb(color)))
            parents.append(parent + '=' + '+'.join(children))
        yield ','.join(parents), metadata


def layouts(pixels,scale):
    plan=detect(pixels)
    if plan is not None:
        center,groups=plan
        if sum(g.copies == 6 for g in groups) >= 6:
            yield from lattice_forms(center, groups, [ink(pixels, center, g, (-1, 0, 1)) for g in groups], scale)
        else:
            yield from forms(center,groups,[ink(pixels,center,g) for g in groups],scale)


def lattice_vectors(parent):
    pitch = parent['pitch']
    cx, cy = parent['center']
    view = ' '.join(number(value/pitch) for value in (-cx, -cy, 256, 256))
    phase = parent['strokes'][0]['turn']*math.tau
    rotation = number((math.degrees(phase)+30) % 60-30)
    color = hex_color(parent['strokes'][0]['color'])
    sectors, rings = [], []
    for stroke in parent['strokes']:
        offset, radius = stroke['offset']/pitch, stroke['radius']/pitch
        turn = (stroke['turn']*math.tau-phase+math.tau/12) % (math.tau/6)-math.tau/12
        x, y = number(offset*math.sin(turn)), number(-offset*math.cos(turn))
        location = (f' cx="{x}"' if x != '0' else '') + (f' cy="{y}"' if y != '0' else '')
        shade = hex_color(stroke['color'])
        paint = '' if shade == color else f' stroke="{shade}"'
        (sectors if offset else rings).append(f'<circle{location} r="{number(radius)}"{paint}/>')
    repeats = ''.join(f'<use href="#s" transform="rotate({angle})"/>' for angle in range(60, 360, 60))
    repeat = '<g id="s">' + ''.join(sectors) + '</g>' + repeats + ''.join(rings)
    header = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}"><g fill="none" stroke="{color}"'
    return [(f'hex-sector-{width}', (header + f' stroke-width="{width/pitch:.5f}" '
             f'transform="rotate({rotation})">{repeat}</g></svg>').encode()) for width in (1.2, 1.8, 2.4, 3.2, 4)]


def vectors(parents):
    def circle(x, y, radius, color):
        position = (f' cx="{x:.1f}"' if x else '') + (f' cy="{y:.1f}"' if y else '')
        return f'<circle{position} r="{radius:.1f}" stroke="{color}"/>'

    cx, cy = parents[0]['center']
    explicit, reusable = [], [f'<g transform="translate({cx:.1f} {cy:.1f})">']
    for i, parent in enumerate(parents):
        count = parent['copies']
        center = np.asarray(parent['center'])
        fixed = []
        if count > 1:
            reusable.append(f'<g id="s{i}">')
        for stroke in parent['strokes']:
            orbit = Orbit(count if stroke['offset'] else 1, stroke['offset'], stroke['radius'], stroke['turn']*math.tau)
            color = hex_color(stroke['color'])
            positions = orbit.centers(np.zeros(2))
            explicit.extend(circle(x, y, orbit.radius, color) for x, y in positions + center)
            (reusable if stroke['offset'] else fixed).append(circle(*positions[0], orbit.radius, color))
        if count > 1:
            reusable.append('</g>')
            reusable.extend(f'<use href="#s{i}" transform="rotate({360*k/count:g})"/>'
                            for k in range(1, count))
        reusable.extend(fixed)
    reusable.append('</g>')
    layouts = [(f'orbit-{kind}-{width}', svg([f'<g fill="none" stroke-width="{width}">', *paths, '</g>']))
               for width in (1, 1.8, 2.6) for kind, paths in (('strokes', explicit), ('reused', reusable))]
    if parents[0].get('layout') == 'hex-lattice':
        layouts.extend(lattice_vectors(parents[0]))
    return layouts
