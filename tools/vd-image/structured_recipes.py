"""Fit editable vertical bar charts and scooter fleets from qualified images."""
from collections import defaultdict
from math import gcd

import cv2
import numpy as np

from prompt_recipes import verify_recipes


def _paint(rgb):
    return '#'+''.join(f'{int(v):02x}' for v in rgb)


def _components(rgb):
    _,_,stats,_ = cv2.connectedComponentsWithStats((rgb.max(axis=2)>27).astype('uint8'),connectivity=8)
    boxes = stats[1:]
    boxes = boxes[boxes[:,4]>=20,:4].astype(float)
    boxes[:,:2] += boxes[:,2:]/2
    return boxes


def _slots(lanes, bays, back):
    step = min(57,192/(bays-1)) if bays>1 else 0
    gap = min(77,142/(lanes-1)) if lanes>1 else 0
    scale = min(1.23,(step or 60)/46)
    slots = []
    for lane in range(lanes):
        y = 141+((lanes-1)/2-lane)*gap
        for bay in range(bays):
            x = 128+(bay-(bays-1)/2)*step
            u = scale*(1-(lane/max(1,lanes-1))*(1-back))
            slots.append((x,y,u))
    return np.asarray(slots)


def _bars(rgb):
    mask = rgb.max(axis=2)>27
    if mask[205:213].sum(axis=1).max()<165:
        return None
    mask[205:] = False
    columns = mask.any(axis=0)
    edges = np.flatnonzero(np.diff(np.r_[False,columns,False])).reshape(-1,2)
    bars = []
    for left,right in edges:
        if right-left<3:
            continue
        center = (left+right)/2
        x = int(center)
        top = int(np.flatnonzero(mask[:,x])[0])
        bars.append((center,right-left,top))
    if not bars:
        return None
    colors,frequencies = np.unique(rgb[mask],axis=0,return_counts=True)
    return np.asarray(bars),_paint(colors[frequencies.argmax()])


def _chart_view(rgb):
    # The horizontal axis spans 200 pixels in the compiler's reference view.
    mask = rgb.max(axis=2)>27
    rows = []
    for y in range(125,247):
        edges = np.flatnonzero(np.diff(np.r_[False,mask[y],False])).reshape(-1,2)
        rows.extend((right-left,left,right,y) for left,right in edges
                    if 124<=right-left<=224 and 0<left<right<256)
    if not rows:
        return rgb,None
    width,left,right,y = max(rows)
    ys = [row for _,l,r,row in rows if l==left and r==right and abs(row-y)<=2]
    zoom = width/200
    # Array centers are half a pixel behind the geometric viewport coordinates.
    dx = (left+right)/2-128
    dy = float(np.mean(ys))-(127.5+81*zoom)
    if zoom==1 and abs(dx)<=.5 and abs(dy)<=1:
        return rgb,None
    if abs(dx)>34 or abs(dy)>34:
        return rgb,None
    mapping = np.asarray([[1/zoom,0,127.5-(127.5+dx)/zoom],
                          [0,1/zoom,127.5-(127.5+dy)/zoom]])
    return cv2.warpAffine(rgb,mapping,(256,256),flags=cv2.INTER_LINEAR),(zoom,float(dx),dy)


def _chart_terms(ratios,n):
    widths = np.full_like(ratios,min(30,196/n*.64)/30)
    return np.column_stack((np.ones_like(ratios),ratios,ratios**2,widths))


def fit(samples):
    chart_x,chart_y = [],[]
    fleet_x,fleet_y = [],[]
    inks = defaultdict(list)
    scales = set()
    chart_count = fleet_count = 0
    for image,recipe in samples:
        rgb = np.asarray(image.convert('RGB'))
        if recipe['kind']=='chart':
            detected = _bars(rgb)
            if detected is None:
                continue
            values = np.asarray(recipe['values'])
            bars,_ = detected
            visible = values>0
            centers = 30+(np.arange(len(values))+.5)*196/len(values)
            if len(bars)!=visible.sum() or np.max(abs(bars[:,0]-centers[visible]))>3:
                continue
            ratios = values[visible]/values.max()
            chart_x.extend(_chart_terms(ratios,len(values)))
            chart_y.extend(bars[:,2]-(207-145*ratios))
            chart_count += 1
        elif recipe['kind']=='fleet':
            lanes,bays,back = (recipe[key] for key in ('lanes','count','backScale'))
            skip = {tuple(pair) for pair in recipe['missing']}
            occupied = [(lane,bay) not in skip for lane in range(1,lanes+1) for bay in range(1,bays+1)]
            slots = _slots(lanes,bays,back)[occupied]
            boxes = _components(rgb)
            if len(boxes)!=len(slots):
                continue
            delta = boxes[:,None,:2]-slots[:,:2]
            delta[:,:,1] += 8*slots[:,2]
            closest = np.square(delta).sum(axis=2).argmin(axis=1)
            if len(set(closest))!=len(boxes):
                continue
            x,y,u = slots[closest].T
            fleet_x.extend(np.column_stack((np.ones_like(u),u)))
            fleet_y.extend(boxes-np.column_stack((x,y,np.zeros_like(u),np.zeros_like(u))))
            inks[recipe['color']].append(rgb.max(axis=(0,1)))
            scales.add(back)
            fleet_count += 1
    model = {'version':1,'training_scenes':{'chart':chart_count,'fleet':fleet_count}}
    if chart_x:
        x,y = np.asarray(chart_x),np.asarray(chart_y)
        # Keep projection corrections small when the corpus has few unequal bars.
        weights = np.linalg.solve(x.T@x+np.diag([.02,.2,.7,.2]),x.T@y)
        model['chart'] = weights.round(8).tolist()
    if fleet_x:
        model['fleet'] = {
            'bounds':np.linalg.lstsq(fleet_x,fleet_y,rcond=None)[0].round(8).tolist(),
            'scales':sorted(scales),
            'inks':{paint:np.median(peaks,axis=0).tolist() for paint,peaks in sorted(inks.items())},
        }
    return model


def _chart_recipes(rgb, calibration):
    detected = _bars(rgb)
    if detected is None:
        return []
    bars,paint = detected
    counts = []
    for n in range(max(2,len(bars)),13):
        step = 196/n
        x = 30+(np.arange(n)+.5)*step
        widths = min(30,step*.64)
        slots = np.abs(bars[:,0,None]-x).argmin(axis=1)
        if len(set(slots))!=len(bars):
            continue
        delta = abs(bars[:,0]-x[slots])+abs(bars[:,1]-widths)/2
        if delta.max()<=4:
            counts.append((delta.mean(),n,slots))
    candidates = []
    for location_error,n,slots in sorted(counts,key=lambda item:item[0])[:2]:
        top = bars[:,2]
        ratios = np.clip((207-top)/145,.001,1)
        for _ in range(2):
            correction = _chart_terms(ratios,n)@calibration
            ratios = np.clip((207-top+correction)/145,.001,1)
        ratios /= ratios.max()
        seen = set()
        for maximum in range(1,41):
            integers = np.rint(ratios*maximum).clip(1).astype(int)
            divisor = gcd(*map(int,integers))
            key = tuple(integers//divisor)
            if key in seen:
                continue
            seen.add(key)
            values = np.zeros(n,dtype=int)
            values[slots] = integers//divisor
            trial = integers/maximum
            estimate = 207-145*trial+_chart_terms(trial,n)@calibration
            score = np.abs(estimate-top).mean()+.06*maximum+location_error
            candidates.append((score,dict(kind='chart',values=values.tolist(),color=paint)))
    return [recipe for _,recipe in sorted(candidates,key=lambda pair:pair[0])[:6]]


def _fleet_recipes(rgb, model):
    boxes = _components(rgb)
    if not 1<=len(boxes)<=24:
        return []
    peak = rgb.max(axis=(0,1))
    inks = model['inks'].copy()
    rounded = (np.rint((peak.astype(float)-140)/(.45*17)).clip(0,15)*17).astype(int)
    inks.setdefault(_paint(rounded),np.floor(rounded*.45+140.5))
    paints = sorted(inks,key=lambda paint:np.square(peak-inks[paint]).sum())[:2]
    bounds = np.asarray(model['bounds'])
    candidates = []
    for lanes in range(1,4):
        for bays in range(1,9):
            if lanes*bays<len(boxes):
                continue
            for back in (model['scales'] if lanes>1 else (1,)):
                slots = _slots(lanes,bays,back)
                x,y,u = slots.T
                predicted = np.column_stack((np.ones_like(u),u))@bounds
                predicted[:,:2] += slots[:,:2]
                costs = np.square((boxes[:,None,:]-predicted)/[2,2,2,2]).sum(axis=2)
                best = costs.argmin(axis=1)
                if len(set(best))!=len(boxes) or costs[np.arange(len(boxes)),best].max()>16:
                    continue
                gaps = [[index//bays+1,index%bays+1] for index in sorted(set(range(lanes*bays))-set(best))]
                score = costs[np.arange(len(boxes)),best].mean()+.3*len(gaps)
                for paint in paints:
                    color_error = np.square(peak-inks[paint]).sum()/100
                    candidates.append((score+color_error,dict(kind='fleet',color=paint,lanes=lanes,count=bays,
                                                              backScale=back,missing=gaps)))
    return [recipe for _,recipe in sorted(candidates,key=lambda pair:pair[0])[:6]]


def reconstruct(image, model, kind, renderer, source, geometry=(), recover_view=True):
    if kind not in model:
        return None
    rgb = np.asarray(image.convert('RGB'))
    view = None
    if kind=='chart' and recover_view:
        rgb,view = _chart_view(rgb)
    recipes = (_chart_recipes(rgb,np.asarray(model[kind])) if kind=='chart'
               else _fleet_recipes(rgb,model[kind]))
    return verify_recipes(image,recipes,renderer,source,geometry,f'learned-{kind}',('compact','standard'),view)
