"""Learn repeated-mark recipes from byte-qualified VD scenes."""
import cv2
import numpy as np

from compare import CODEC_POLICY, TOLERANCE, compare_f, error, features
from text_vd import adjusted_view, compile_scenes

RECIPE_MAX_ERROR = .06


def _bands(values):
    bands = []
    for value in sorted(values):
        if not bands or value-bands[-1][0]>3:
            bands.append([])
        bands[-1].append(value)
    return bands


def _observations(image):
    rgb = np.asarray(image.convert('RGB'))
    if rgb.shape!=(256,256,3):
        return None
    mask = (rgb.max(axis=2)>=27).astype('uint8')
    # Join the antialiased fragments of thin rings before counting marks.
    dilated = cv2.dilate(mask,np.ones((3,3),np.uint8))
    _,labels,stats,_ = cv2.connectedComponentsWithStats(dilated,connectivity=8)
    marks = []
    for index,(x,y,w,h,_) in enumerate(stats[1:],1):
        crop = mask[y:y+h,x:x+w]*(labels[y:y+h,x:x+w]==index)
        ys,xs = np.nonzero(crop)
        if len(xs)<10:
            continue
        contours,_ = cv2.findContours(crop,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        contour = max(contours,key=cv2.contourArea)
        area = cv2.contourArea(contour)
        _,(cw,ch),_ = cv2.minAreaRect(contour)
        if not area or not cw or not ch:
            continue
        filled = cv2.drawContours(np.zeros_like(crop),[contour],0,1,cv2.FILLED).sum()
        moment = cv2.HuMoments(cv2.moments(contour))[0,0]
        marks.append((x+xs.mean(),y+ys.mean(),len(xs),area,
                      [area/(cw*ch),10*moment,len(xs)/filled]))

    count = len(marks)
    if not 2<=count<=64:
        return None
    xs,ys,areas,_,_ = zip(*marks)
    columns,rows = len(_bands(xs)),len(_bands(ys))
    dimensions = {'count':count}
    if rows==1:
        layout,order = 'row',xs
    elif columns==1:
        layout,order = 'column',ys
    elif 2<=rows<=8 and 2<=columns<=8 and rows*columns==count:
        layout,order = 'grid',xs
        dimensions = dict(rows=rows,columns=columns)
    else:
        layout = 'orbit'
        dx,dy = 127.5-np.asarray(xs),127.5-np.asarray(ys)
        order = (np.arctan2(dx,dy)+.12)%(2*np.pi)
        areas = np.hypot(dx,dy)
    if layout!='grid' and count>24:
        return None

    # Linear size spread in screen order. For orbits the same parent spread
    # scales the offset, so radius from the center is the cleaner signal.
    order = np.asarray(order)
    positions = (order-order.min())/max(order.max()-order.min(),1e-6)
    sizes = np.asarray(areas,dtype=float)
    if layout!='orbit':
        sizes = np.sqrt(sizes)
    slope = np.dot(positions-positions.mean(),sizes/sizes.max()) / max(1e-6,positions.var()*count)
    largest = sorted(marks,key=lambda mark:mark[3],reverse=True)[:3]
    shape = np.median([mark[4] for mark in largest],axis=0)
    peak = rgb.max(axis=(0,1))
    color = '#'+''.join(f'{channel:02x}' for channel in peak)
    return shape,[float(slope)],dict(kind='shapes',layout=layout,color=color,**dimensions)


def fit(samples):
    """Fit shape and taper centroids. Samples carry a qualified image and its recipe."""
    by_shape,by_taper = {},{}
    for image,recipe in samples:
        if not (observed := _observations(image)):
            continue
        shape,taper,_ = observed
        label = 'disc' if recipe['shape'] in ('dot','circle') else recipe['shape']
        by_shape.setdefault(label,[]).append(shape)
        by_taper.setdefault(recipe['taper'],[]).append(taper)
    return {
        'version':1,
        'shape':{label:np.mean(values,axis=0).round(8).tolist() for label,values in sorted(by_shape.items())},
        'taper':{label:np.mean(values,axis=0).round(8).tolist() for label,values in sorted(by_taper.items())},
        'training_scenes':sum(map(len,by_shape.values())),
    }


def propose(image, model):
    """Propose a bounded set of recipes without seeing the source program."""
    if not (observed := _observations(image)) or not model['shape'] or not model['taper']:
        return []
    shape,taper,dimensions = observed

    def ranked(centroids, features):
        return sorted(centroids,key=lambda label:np.square(np.asarray(centroids[label])-features).sum())

    shapes = ranked(model['shape'],shape)[:2]
    tapers = ranked(model['taper'],taper)[:2]
    return [dict(dimensions,shape=variant,taper=change) for change in tapers for label in shapes
            for variant in (('dot','circle') if label=='disc' else (label,))]


def reconstruct(image, model, renderer, source, geometry=()):
    return verify_recipes(image,propose(image,model),renderer,source,geometry,'learned-shapes')


def verify_recipes(image, recipes, renderer, source, geometry, method, encodings=('standard',), view=None):
    if not recipes:
        return None
    target = features(image)
    prepared = [(recipe,encoding) for recipe in recipes for encoding in encodings]
    compiled = compile_scenes([{'recipe':recipe,'encoding':encoding} for recipe,encoding in prepared])
    candidates = []
    seen = set()
    for result,(_,encoding) in zip(compiled,prepared,strict=True):
        scene = result['scene']
        if view:
            scene = adjusted_view(scene,*view)
        identity = scene['f'],scene['g']
        if identity in seen:
            continue
        seen.add(identity)
        picture = renderer.render_document(scene['document'],scene['f'])
        score = error(target,picture),scene['fBytes']
        candidates.append((score,scene,picture,encoding))
        if score[0]==0 and (len(encodings)==1 or encoding==encodings[-1]):
            break
    candidate = min(candidates,key=lambda entry:entry[0])

    def measure(entry):
        _,scene,picture,encoding = entry
        report = compare_f(image,picture,scene['f'],renderer,source,max_error=RECIPE_MAX_ERROR,
                           geometry=[*geometry,('recipe-svg',scene['svg'].encode())])
        report.update(method=method,renders=len(candidates),recipe=scene['recipe'],
                      encoding=encoding,policy=CODEC_POLICY)
        if view:
            report['view'] = dict(zip(('zoom','dx','dy'),view,strict=True))
        return scene,picture,report

    best = measure(candidate)
    if len(encodings)>1 and not best[2]['accepted']:
        best_error,best_bytes = candidate[0]
        shorter = [entry for entry in candidates if entry[0][0]<=min(RECIPE_MAX_ERROR,best_error+TOLERANCE)
                   and entry[0][1]<best_bytes]
        if shorter:
            compact = measure(min(shorter,key=lambda entry:(entry[0][1],entry[0][0])))
            if compact[2]['accepted']:
                return compact
    return best
