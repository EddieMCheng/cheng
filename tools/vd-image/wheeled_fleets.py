"""Fit repeated wheeled frames through editable F parents."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
import gzip
import re
import string

import numpy as np

from compare import MAX_ERROR, compare_f, error, features, hex_color, svg
from scene import Camera, SIZE, document, number, prop
from wheeled_frames import agreement, frame, partition


CAMERA = Camera(32, .031, bb=0)


def trend(values):
    measured = np.asarray(values)
    design = np.c_[np.ones(len(measured)),np.arange(len(measured))]
    predicted = design @ np.linalg.lstsq(design,measured,rcond=None)[0]
    return predicted, float(np.max(abs(predicted-measured)))


@dataclass
class Lane:
    members: tuple
    positions: np.ndarray
    scales: np.ndarray
    light: np.ndarray
    residual: float


def radii(part):
    return np.array([r[2] for r in part.rims])/np.mean(part.ratio)/part.span


def related(a, b):
    if np.linalg.norm(a.paint/a.paint.sum()-b.paint/b.paint.sum())>.084:
        return False
    return np.max(abs(radii(a)-radii(b)))<=.044 and max(agreement(a,b),agreement(b,a))<=.19


def families(parts):
    clusters = []
    for index in sorted(range(len(parts)),key=lambda i: -parts[i].span):
        peer = next((group for group in clusters if all(related(parts[i],parts[index]) for i in group)),None)
        if peer is None:
            clusters.append([index])
        else:
            peer.append(index)
    return clusters


def lane_options(parts, indexes):
    ref = parts[indexes[0]]
    ref_ink = np.linalg.norm(ref.paint)
    possible = []
    for n in range(1,len(indexes)+1):
        for group in combinations(indexes,n):
            for axis in (0,1) if n>=3 else (0,):
                order = tuple(sorted(group,key=lambda i:(parts[i].center[axis],i)))
                pos, offset = trend([parts[i].center for i in order])
                wheelbase, difference = trend([parts[i].span for i in order])
                light, paint_diff = trend([np.linalg.norm(parts[i].paint)/ref_ink for i in order])
                if offset>1.26 or difference>.92 or paint_diff>.13:
                    continue
                flags = sum(1<<indexes.index(i) for i in order)
                possible.append((flags,Lane(order,pos,wheelbase/ref.span,light,offset+difference)))
    return possible


def prepare(image):
    parts = partition(image)
    if not parts:
        return None
    groups = families(parts)
    lanes = [lane_options(parts,group) for group in groups]
    return parts,groups,lanes


def key_name(index):
    if index<26:
        return string.ascii_uppercase[index]
    return string.ascii_uppercase[(index-26)%26]+string.ascii_lowercase[(index-26)//26]



def cover(options, make_parent, amount):
    """Exactly cover the objects, minimizing actual UTF-8 parent lengths."""
    parents = [(mask,lane,make_parent(lane)) for mask,lane in options]

    @lru_cache(maxsize=None)
    def solve(left):
        if not left:
            return (0,0,0),()
        first = left & -left
        best = None
        for mask,lane,form in parents:
            if mask & first and mask & left==mask:
                tail, remaining = solve(left ^ mask)
                score = (tail[0]+len(form.encode())+1,tail[1]+1,tail[2]+lane.residual)
                if best is None or score<best[0]:
                    best = score,((lane,form),)+remaining
        return best

    return solve((1<<amount)-1)[1]


def spread_prop(name, values, places):
    default = int(name in 'urgb')
    if len(values) == 1:
        return prop(name, float(values[0]), default=default, places=places)
    start, end = values[0], values[-1]
    step = (round(float(end), places)-round(float(start), places))*len(values)/(2*(len(values)-1))
    return prop(name, float(end-step), step, default, places=places)


def parent(lane, paint, children, camera):
    unit = SIZE/2*camera.vp*camera.vu
    positions = (lane.positions-SIZE/2)*np.array([1,-1])/unit
    places = 2
    if camera.vu < .031:
        positions = np.rint(positions)
        places = 1
    scale = lane.scales.copy()
    if np.ptp(scale)<.033:
        scale.fill(scale.mean())
    axes = dict(x=positions[:,0],y=positions[:,1],u=scale)
    axes.update({name:np.full(len(scale),value) for name,value in zip('rgb',paint,strict=True)})
    prefix = 'j' if len(scale)==1 else f'j*-{len(scale)}'
    return prefix+''.join(spread_prop(axis,value,places if axis in 'xy' else 2)
                          for axis,value in axes.items())+'='+children


def motif_svg(label, points, paths, wheels, frame_paint, wheel_paint):
    def coordinate(point):
        x,y = point
        return number(x,1)+' '+number(y,1)

    strokes = ''.join('M'+' '.join(coordinate(points[i]) for i in path) for path in paths)
    rims = ''.join(f'<circle cx="{number(x,1)}" cy="{number(y,1)}" r="{number(radius,1)}" '
                   'vector-effect="non-scaling-stroke"/>' for x,y,radius in wheels)
    return (f'<g id="{label}"><g stroke="{hex_color(wheel_paint)}">{rims}</g>'
            f'<path d="{strokes}" stroke="{hex_color(frame_paint)}" vector-effect="non-scaling-stroke"/></g>')


def serialize(plan, camera, tolerance, separate_ink, gain):
    parts,groups,all_lanes = plan
    library,forms,reports,motifs,placements = [],[],[],[],[]
    unit = SIZE/2*camera.vp*camera.vu
    whole_units = camera.vu < .031
    places = 1 if whole_units else 2
    for indexes, options in zip(groups,all_lanes,strict=True):
        reference = parts[indexes[0]]
        geometry = frame(reference,tolerance)
        if geometry is None:
            return None
        vertices, paths, frame_ink = geometry
        paint = np.clip(np.round(frame_ink*gain/255,1),.05,1)
        wheel_ink = np.minimum(reference.paint*gain,255)
        if not separate_ink:
            paint = (paint+wheel_ink/255)*.5
            wheel_ink = paint*255
        wheel_tint = ''.join(prop(name,value,default=1,places=1) for name,value in
                             zip('rgb',wheel_ink/255/paint,strict=True)) if separate_ink else ''

        def position(point):
            return reference.screen(point)-reference.center

        def spatial(value):
            return float(round(value/unit) if whole_units else value/unit)

        def xy(point):
            x,y = point
            return prop('x',spatial(x),places=places)+prop('y',spatial(-y),places=places)

        points = [position(v) for v in vertices]
        wheels = [(*position((x,y)),radius/np.mean(reference.ratio)) for x,y,radius in reference.rims]
        names = [key_name(len(library)+i) for i in range(len(points))]
        keys = [name+xy(point) for name,point in zip(names,points,strict=True)]
        strokes = []
        for path in paths:
            labels = [names[i] for i in path]
            # The final sentinel makes the default d sample the preceding keys exactly.
            strokes.append('.'.join(labels+[labels[-1]])+f'*-{len(path)}*4a')
        wheel_params = [xy((x,y))+prop('u',spatial(radius),places=places)+'*v±.5'
                        for x,y,radius in wheels]
        rings = [name+'*-32'+value+'*3a'+wheel_tint for name,value in zip('qm',wheel_params,strict=True)]
        inline = '+'.join(strokes+rings)
        chosen = cover(options,lambda lane: parent(lane,paint,inline,camera),len(indexes))
        cached = 0
        if len(chosen)>1:
            names = [key_name(len(library)+len(keys)+i) for i in range(2)]
            referenced = '+'.join(strokes+[name+'.'+name+'*-32*3a' for name in names])
            stored = [name+value+wheel_tint for name,value in zip(names,wheel_params,strict=True)]
            proposal = cover(options,lambda lane: parent(lane,paint,referenced,camera),len(indexes))
            if sum(len((text+',').encode()) for _,text in chosen) > (
                    sum(len((text+',').encode()) for _,text in proposal)+sum(len((key+'+').encode()) for key in stored)):
                keys.extend(stored)
                chosen = proposal
                cached = len(stored)
        library.extend(keys)
        label = string.ascii_lowercase[len(motifs)]
        motifs.append(motif_svg(label,points,paths,wheels,paint*255,wheel_ink))
        for lane,form in chosen:
            forms.append(form)
            reports.append(dict(kind='wheeled-frame',copies=len(lane.members),children=len(strokes)+2,
                                objects=list(lane.members),wheel_keys=cached,
                                centers=lane.positions.tolist(),scales=lane.scales.tolist()))
            for (x,y),scale in zip(lane.positions,lane.scales,strict=True):
                u = number(scale)
                placements.append(f'<use href="#{label}" transform="matrix({u} 0 0 {u} {number(x,1)} {number(y,1)})"/>')
    vector = svg(['<g fill="none"><defs>',*motifs,'</defs>',*placements,'</g>'])
    return ','.join(['k*0='+'+'.join(library),*forms]),reports,vector


def compact_source(path, target, renderer):
    if path.suffix.lower() != '.svg':
        return []
    raw = path.read_bytes()
    decimals = re.sub(rb'(?<![\w#])0\.(\d+)',rb'.\1',raw)

    def path_relative(match, axes):
        literal = match[1]
        if not re.fullmatch(rb'(?:[ML]-?\d+ -?\d+)+',literal):
            return match[0]
        x,y = 0,0
        pieces = []
        previous = ''
        for command,px,py in re.findall(rb'([ML])(-?\d+) (-?\d+)',literal):
            a,b = int(px),int(py)
            if axes and command==b'L' and y==b:
                kind, args = 'h',str(a-x)
            elif axes and command==b'L' and x==a:
                kind, args = 'v',str(b-y)
            else:
                kind = command.decode().lower()
                args = f'{a-x}'+(' ' if b>=y else '')+f'{b-y}'
            prefix = kind
            if kind==previous and kind!='m':
                prefix = '' if args.startswith('-') else ' '
            pieces.append(prefix+args)
            previous = kind
            x,y = a,b
        return b'd="'+''.join(pieces).encode()+b'"'

    variants = [('source-decimals',decimals)]
    for axes,name in ((False,'source-relative'),(True,'source-axis-paths')):
        relative = re.sub(rb'(?<![\w-])d="([^"]+)"',lambda match:path_relative(match,axes),decimals)
        matrix = re.sub(rb'translate\((-?\d+) (-?\d+)\) scale\(([\d.]+)\)',
                        rb'matrix(\3 0 0 \3 \1 \2)',relative)
        variants.extend(((name,relative),(name+'-matrix',matrix)))
        if b'viewBox=' not in relative:
            box = relative.replace(b' width="256" height="256"',b' viewBox="0 0 256 256"',1)
            variants.append((name+'-viewbox',box))
    return [item for item, image in zip(variants,renderer.svg_batch([r for _,r in variants]),strict=True)
            if image.tobytes()==target.tobytes()]


def fit(target, renderer, path, budget, fixed=None):
    if budget<1 or fixed is not None and fixed.vp!=CAMERA.vp:
        return None,0,None,()
    plan = prepare(target)
    if plan is None:
        return None,0,None,()
    reference = features(target)
    vectors = compact_source(path,target,renderer)
    byte_limit = path.stat().st_size
    if path.suffix.lower()=='.svg':
        byte_limit = min(byte_limit,*(len(gzip.compress(raw,compresslevel=9,mtime=0))
                         for _,raw in [('supplied',path.read_bytes()),*vectors]))
    variants = ((4.8,.25,True,1.32),(7,.5,True,1.28),(4.8,1,False,1.28),
                (4.8,.5,True,1.32),(4.8,.25,False,1.28),(4.8,None,True,1.32))
    proposals = []
    seen = set()
    for tolerance,grid,ink,gain in variants:
        if fixed:
            camera = Camera(fixed.vp,fixed.vu,fixed.vs,fixed.vb,bb=0)
        else:
            camera = Camera(32,grid/(SIZE/2*32),bb=0) if grid else CAMERA
        compiled = serialize(plan,camera,tolerance,ink,gain)
        if compiled is None:
            continue
        f,parents,vector = compiled
        if (f,camera) not in seen:
            seen.add((f,camera))
            proposals.append((len(f.encode()),f,parents,vector,camera))
    # A source encoding with the same pixels is an upper bound for any qualifying F.
    affordable = [item for item in proposals if item[0]<=byte_limit]
    shortlist = affordable[:budget] or sorted(proposals,key=lambda item:item[0])[:1]
    alternatives = list(vectors)
    known = {raw for _,raw in alternatives}
    for index,(_,_,_,vector,_) in enumerate(proposals):
        if vector not in known:
            known.add(vector)
            alternatives.append((f'fitted-fleet-{index}',vector))
    trials = []
    for _,f,parents,_,camera in shortlist:
        image = renderer.render_document(document(f,camera),f)
        trials.append((error(reference,image),f,image,parents,camera))
    best = view = None
    for _,f,image,parents,camera in sorted(trials,key=lambda row:(row[0]>MAX_ERROR,row[0],len(row[1].encode()))):
        gate = compare_f(target,image,f,renderer,path,geometry=alternatives)
        if best is None or gate['accepted']:
            best,view = (f,image,parents,gate),camera
        if gate['accepted']:
            break
    return best,len(trials),view,alternatives
