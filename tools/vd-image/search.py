"""Procedural curriculum, contour baseline, and VD-scored refinement."""
import math
import random

import cv2
import numpy as np

from compare import TOLERANCE, error, features
from scene import MAX_SHAPES, SIZE, Camera, Shape, position, serialize, with_value

FAMILIES = ('element', 'pair', 'row', 'layers', 'radial', 'asymmetric', 'stamps', 'taper', 'arc', 'list')
HELD_OUT = {'radial': 'validation', 'asymmetric': 'test'}
PALETTE = ((255,255,255),(255,0,0),(0,255,0),(0,0,255),(255,255,0),(0,255,255),(255,0,255))
LIST_VIEWS = (Camera(32,.031),Camera(16,.063),Camera(8,.125))


def make(kind,x,y,u=0,v=0,n=0,color=(255,255,255)):
    return Shape(kind,int(x),int(y),int(u),int(v),int(n),*(int(c) for c in color))


def authored_position(x,y):
    r=math.hypot(x,y)
    k=math.atan(r)/r if r else 1
    return min(255,max(0,round(128*(1+x*k)))),min(255,max(0,round(128*(1-y*k))))


def sample(seed):
    rng=random.Random(seed)
    family=FAMILIES[seed % len(FAMILIES)]
    color=rng.choice(PALETTE)
    x,y=rng.randint(78,178),rng.randint(78,178)
    radius=rng.randint(8,45)
    if family=='element':
        kind=rng.choice(('point','line','ring','polygon','triangle'))
        if kind=='point':
            shapes=[make(kind,x,y,color=color)]
        elif kind=='line':
            shapes=[make(kind,x,y,rng.randint(16,240),rng.randint(16,240),color=color)]
        else:
            shapes=[make(kind,x,y,radius,n=rng.randint(3,12) if kind=='polygon' else 0,color=color)]
    elif family=='row':
        shapes=[make('repeat',rng.randint(32,80),y,rng.randint(60,140),rng.randint(84,170),rng.randint(4,16),color)]
    elif family=='pair':
        shapes=[make('ring',x-32,y,radius,color=color),make('ring',x+32,y,radius,color=rng.choice(PALETTE))]
    elif family=='radial':
        shapes=[make('polygon',x,y,r,0,u_n,rng.choice(PALETTE))
                for r,u_n in ((radius,6),(radius+12,12))]
    elif family=='layers':
        shapes=[make('triangle',x,y,radius,color=color),make('line',x-36,y+10,x+37,y-15,color=rng.choice(PALETTE))]
    elif family=='list':
        count=rng.randint(3,5)
        rows=rng.choice((True,False))
        color=rng.choice(PALETTE)
        x=rng.uniform(.05,.3)
        spacing=rng.uniform(.18,.27)
        u=rng.randint(45,68)
        v=rng.randint(12,25)
        shapes=[]
        for j in range(count):
            y=(j-(count-1)/2)*spacing
            if rows:
                shapes.append(make('ring',*authored_position(x-.8,y),8,v=1,color=color))
            shapes.append(make('bar',*authored_position(x,y),u,v=v,color=color))
    elif family in ('taper','arc'):
        count=rng.randint(4,7)
        start=rng.uniform(-.5,.5)
        direction=rng.choice((-1,1))
        orbit=rng.uniform(.46,.78)
        offset=rng.uniform(-.12,.12)
        shapes=[]
        for j in range(count):
            step=j/(count-1)
            if family=='arc':
                angle=math.tau*(start+direction*step*.55)
                px,py=orbit*math.sin(angle)+offset,orbit*math.cos(angle)
                u=10
            else:
                angle=math.tau*start
                fraction=(step-.5)*1.36
                px,py=fraction*math.sin(angle)+offset,fraction*math.cos(angle)
                u=round(128*math.atan(.035+step*.075))
            shapes.append(make('ring',*authored_position(px,py),u,v=1,color=color))
    elif family=='stamps':
        count=rng.randint(3,7)
        u=rng.randint(6,25)
        dx,dy=rng.choice(((.16,0),(0,.16),(.12,.12),(.12,-.12)))
        kind=rng.choice(('ring','polygon'))
        shapes=[]
        for row in range(rng.randint(1,3)):
            for col in range(count):
                j=col-(count-1)/2
                px,py=j*dx-row*dy,j*dy+row*dx
                r=math.hypot(px,py)
                scale=math.atan(r)/r if r else 1
                shapes.append(make(kind,round(128*(1+px*scale)),round(128*(1-py*scale)),u,
                                   v=1 if kind=='ring' else 33,n=0 if kind=='ring' else 4,color=color))
    else:
        shapes=[make('ring',x,y,radius,color=color),make('triangle',x+18,y-22,radius+4,color=rng.choice(PALETTE)),
                make('point',x-36,y+30,color=rng.choice(PALETTE))]
    if family not in ('stamps','taper','arc','list') and rng.random()<.5:
        shapes=[with_value(s,3,rng.randrange(2)+2*rng.randrange(128)) if s.kind=='polygon'
                else with_value(s,3,1) if s.kind=='ring' else s for s in shapes]
    if family=='pair' and seed%4==1:
        s=shapes[0]
        shapes=[with_value(with_value(s,2,max(2,s.u-5)),3,2),with_value(s,3,1),shapes[1]]
    return family,HELD_OUT.get(family,'train'),shapes


def baseline(target):
    pixels=np.asarray(target)
    quantized=np.asarray(target.quantize(colors=8).convert('RGB'))
    shapes=[]
    for color in np.unique(quantized.reshape(-1,3),axis=0):
        if max(color)<24:
            continue
        binary=np.all(quantized==color,axis=2).astype(np.uint8)
        count,labels,stats,centers=cv2.connectedComponentsWithStats(binary)
        for i in range(1,count):
            if stats[i,4]<2:
                continue
            y,x=np.nonzero(labels==i)
            pts=np.stack((x,y),axis=1).astype(np.float32)
            cx,cy=np.round(centers[i]).astype(int)
            width,height=stats[i,2:4]
            if max(width,height)<=3:
                primitives=[make('point',cx,cy,color=color)]
            else:
                _,vectors,values=cv2.PCACompute2(pts,mean=None) if len(pts)>2 else (None,None,None)
                if values is None or values.size<2 or values[1,0]<max(1,values[0,0]*.028):
                    along=pts @ vectors[0] if vectors is not None else np.arange(len(pts))
                    a,b=pts[along.argmin()],pts[along.argmax()]
                    primitives=[make('line',*a,*b,color=color)]
                else:
                    mask=(labels==i).astype(np.uint8)
                    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
                    contour=max(contours,key=cv2.contourArea)
                    vertices=cv2.approxPolyDP(contour,max(1.5,cv2.arcLength(contour,True)*.025),True)[:,0]
                    radius=min(95,max(1,round((width+height)/4)))
                    if len(vertices)==3 and len(pts)>width*height*.2:
                        primitives=[make('triangle',cx,cy,radius,color=color)]
                    elif len(vertices)>=7 and abs(width-height)<max(width,height)*.3:
                        primitives=[make('ring',cx,cy,radius,color=color)]
                    else:
                        primitives=[make('line',*a,*b,color=color)
                                    for a,b in zip(vertices,np.roll(vertices,-1,axis=0))]
            shapes.extend((stats[i,4],s) for s in primitives)
    shapes.sort(key=lambda pair:-pair[0])
    if not shapes:
        y,x=np.unravel_index(np.max(pixels,axis=2).argmax(),pixels.shape[:2])
        return [make('point',x,y,color=pixels[y,x])]
    return [s for _,s in shapes[:MAX_SHAPES]]


def fit_ring(region, color):
    y,x=np.nonzero(region)
    if not 15<=len(x)<=4096:
        return None
    xy=np.array([position(a+.5,b+.5) for a,b in zip(x,y)])
    squared=np.square(xy).sum(axis=1)
    ax,ay,d=np.linalg.lstsq(np.column_stack((2*xy,np.ones(len(x)))),squared,rcond=None)[0]
    radius_squared=d+ax*ax+ay*ay
    if radius_squared<=0:
        return None
    radius=math.sqrt(radius_squared)
    residual=np.sqrt(np.square(np.linalg.norm(xy-(ax,ay),axis=1)-radius).mean())
    if radius<.04 or residual>min(.013,radius*.11):
        return None
    distance=math.hypot(ax,ay)
    scale=math.atan(distance)/distance if distance else 1
    x,y,u=round(128*(1+ax*scale)),round(128*(1-ay*scale)),round(128*math.atan(radius))
    if 0<=x<256 and 0<=y<256 and u:
        return make('ring',x,y,u,color=color)
    return None


def regular_outline(contour, color, filled=False):
    vertices=cv2.approxPolyDP(contour,max(1.5,cv2.arcLength(contour,True)*.024),True)[:,0]
    (cx,cy),radius=cv2.minEnclosingCircle(contour)
    _,_,w,h=cv2.boundingRect(contour)
    if not 3<=len(vertices)<=12 or not .6<=w/h<=1.65:
        return None
    n=len(vertices)
    if 6<=n<=9 and abs(w-h)<=max(w,h)*.18:
        distances=np.linalg.norm(vertices-(cx,cy),axis=1)
        if distances.std()<=radius*.08:
            return make('ring',round(cx),round(cy),min(185,max(1,round(radius))),v=int(filled),color=color)
    x,y=(vertices-(cx,cy)).T
    angles=np.arctan2(x,-y)+math.pi
    phase=np.angle(np.exp(1j*n*angles).mean())/n
    v=int(filled)+2*(round(phase*128/math.tau)%128)
    return make('polygon',round(cx),round(cy),min(185,max(1,round(radius))),v=v,n=n,color=color)


def outline_baseline(target):
    pixels=np.asarray(target)
    mask=(pixels.max(axis=2)>40).astype(np.uint8)
    count,labels,stats,_=cv2.connectedComponentsWithStats(mask)
    regular,traced,bands=[],[],[]
    for i in sorted(range(1,count),key=lambda index:-stats[index,4])[:8]:
        _,_,w,h,area=stats[i]
        if area<2:
            continue
        region=labels==i
        contours,hierarchy=cv2.findContours(region.astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        outer=max((j for j,entry in enumerate(hierarchy[0]) if entry[3]<0),
                  key=lambda j:cv2.contourArea(contours[j]))
        contour=contours[outer]
        vertices=cv2.approxPolyDP(contour,max(1.5,cv2.arcLength(contour,True)*.024),True)[:,0]
        (cx,cy),_=cv2.minEnclosingCircle(contour)
        color=tuple(np.percentile(pixels[region],85,axis=0).astype(int))
        path=vertices[:16]
        fallback=[make('line',*a,*b,color=color) for a,b in zip(path,np.roll(path,-1,axis=0))] if len(path)>=2 else []
        ring=fit_ring(region,color) if .6<=w/h<=1.65 else None
        filled=area>cv2.contourArea(contour)*.82
        primitive=ring or regular_outline(contour,color,filled)
        if max(w,h)<=3:
            shapes=[make('point',round(cx),round(cy),color=color)]
        else:
            shapes=[primitive] if primitive else fallback
        regular.extend(shapes)
        traced.extend(fallback or shapes)
        holes=[c for c,entry in zip(contours,hierarchy[0]) if entry[3]==outer]
        if primitive and len(holes)==1 and cv2.contourArea(contour)-cv2.contourArea(holes[0])>0:
            outside=regular_outline(contour,color,filled=True)
            inside=regular_outline(holes[0],color,filled=True)
            if outside and inside and outside.kind==inside.kind and outside.n==inside.n:
                # VD visits groups in reverse order; cut the hole after drawing the fill.
                cut=with_value(inside,3,2) if inside.kind=='ring' else with_value(inside,4,inside.n+16)
                bands.extend((cut,outside))
                continue
        bands.extend(shapes)
    return [p[:MAX_SHAPES] for p in (bands,regular,traced) if p]


def repeated_fills(target, view):
    pixels=np.asarray(target)
    mask=(pixels.max(axis=2)>64).astype(np.uint8)
    count,labels,stats,centers=cv2.connectedComponentsWithStats(mask)
    if not 3<=count-1<=MAX_SHAPES:
        return []
    sizes=stats[1:,2:4]
    w,h=np.median(sizes,axis=0)
    if np.min(sizes)<4 or np.any((sizes[:,0]/sizes[:,1]<.8)|(sizes[:,0]/sizes[:,1]>1.25)):
        return []
    uniform=np.max(np.abs(sizes-(w,h)))<=max(3,w*.16)
    forms=stats[1:,4]/(sizes[:,0]*sizes[:,1])
    if np.ptp(forms)>.14:
        return []
    centers=centers[1:]+.5
    colors=np.array([np.percentile(pixels[labels==i],85,axis=0) for i in range(1,count)])
    if np.ptp(colors,axis=0).max()>28:
        return []
    color=np.round(np.median(colors,axis=0)).astype(int)
    disk=np.median(forms)<.88
    radius=(w+h)/4*(1 if disk else math.sqrt(2))
    if max(radius,sizes.max(),np.linalg.norm(centers-128,axis=1).max())>=128*view.vp*math.pi/2:
        return []
    # Fit world-space rows using the inverse of VD's radial projection.
    def inverse(point):
        xy=(point-128)/128*np.array([1,-1])
        r=np.linalg.norm(xy)
        return xy*(math.tan(r/view.vp)/(r*view.vu)) if r else xy

    world=np.array([inverse(c) for c in centers])
    def vd_radius(r):
        return max(1,round(128*math.atan(math.tan(r/128/view.vp)/view.vu)))

    uu=vd_radius(radius)
    individual=[vd_radius(r) for r in sizes.mean(axis=1)/2*(1 if disk else math.sqrt(2))]
    candidates=[]
    for axis in (0,1):
        # Cluster along the other screen axis before fitting the world-space line.
        rows=[]
        for j in sorted(range(len(centers)),key=lambda j:centers[j,1-axis]):
            if not rows or abs(centers[j,1-axis]-centers[rows[-1][0],1-axis])>max(2,h*.16):
                rows.append([])
            rows[-1].append(j)
        if not any(len(row)>=2 for row in rows):
            continue
        parts=[]
        for row in rows:
            row.sort(key=lambda j:centers[j,axis])
            pts=world[row]
            if len(row)>=3:
                fitted=np.linspace(pts[0],pts[-1],len(row))
                if np.max(np.linalg.norm(pts-fitted,axis=1))<.085:
                    pts=fitted
            for index,point in zip(row,pts):
                x,y=authored_position(*point)
                parts.append(make('ring' if disk else 'polygon',x,y,uu if uniform else individual[index],
                                  v=1 if disk else 33,n=0 if disk else 4,color=color))
        candidates.append((parts,view))
    if disk:
        # Infer disk size from its second moment after unprojecting the silhouette.
        # Pixel bounding boxes underestimate disks compressed near the viewport edge.
        for j in range(count-1):
            y,x=np.nonzero(labels==j+1)
            pts=(np.column_stack((x+.5,y+.5))-128)/128*np.array([1,-1])
            dist=np.linalg.norm(pts,axis=1)
            if dist.max()>=view.vp*math.pi/2:
                continue
            factors=np.divide(np.tan(dist/view.vp),dist,out=np.full_like(dist,1/view.vp),where=dist!=0)
            pts*=factors[:,None]/view.vu
            world[j]=pts.mean(axis=0)
            radius=math.sqrt(2*np.square(pts-world[j]).sum(axis=1).mean())
            individual[j]=max(1,round(128*math.atan(radius)))
    if disk and uniform and count>=4:
        # Put the seam of atan2 in the largest gap, so an arc crossing a turn is one sequence.
        xy=world-world[0]
        axis,_,rank,_=np.linalg.lstsq(2*xy,np.square(xy).sum(axis=1),rcond=None)
        if rank==2:
            phase=np.arctan2(*(xy-axis).T)
            order=np.argsort(phase)
            gap=np.diff(np.r_[phase[order],phase[order[0]]+math.tau])
            order=np.roll(order,-int(gap.argmax())-1)
            uu=round(float(np.median(individual)))
            parts=[make('ring',*authored_position(*world[j]),uu,v=1,color=color) for j in order]
            if serialize(parts).count('=')==1:
                candidates.append((parts,view))
    if not uniform:
        # A diagonal gradient may never be clustered into horizontal or vertical rows.
        axis=world[np.argmax(np.linalg.norm(world-world[0],axis=1))]-world[0]
        order=np.argsort(world@axis)
        parts=[make('ring' if disk else 'polygon',*authored_position(*world[j]),individual[j],
                    v=1 if disk else 33,n=0 if disk else 4,color=color) for j in order]
        if serialize(parts).count('=')==1:
            candidates.append((parts,view))
    return candidates


def list_fills(target, view):
    if view.vp<1:
        return []
    pixels=np.asarray(target)
    mask=(pixels.max(axis=2)>64).astype(np.uint8)
    count,labels,stats,centers=cv2.connectedComponentsWithStats(mask)
    bars=[i for i in range(1,count) if stats[i,2]>=4*max(1,stats[i,3]) and stats[i,3]>=3]
    if not 3<=len(bars)<=8:
        return []
    width,height=np.median(stats[bars,2:4],axis=0)
    if np.max(np.abs(stats[bars,2:4]-(width,height)))>max(2,height*.16):
        return []
    bars.sort(key=lambda i:centers[i,1])
    dots=[i for i in range(1,count) if i not in bars]
    if dots and (len(dots)!=len(bars) or any(stats[i,2]>2*stats[i,3] for i in dots)):
        return []
    dots.sort(key=lambda i:centers[i,1])
    if dots and any(abs(centers[d,1]-centers[b,1])>3 or centers[d,0]>=centers[b,0]
                    for d,b in zip(dots,bars)):
        return []

    def inverse(point):
        xy=(point+.5-128)/128*np.array([1,-1])
        r=np.linalg.norm(xy)
        return xy*(math.tan(r/view.vp)/(r*view.vu)) if r else xy

    def radius(r):
        return max(1,round(128*math.atan(math.tan(r/128/view.vp)/view.vu)))

    def color(ids):
        return tuple(np.round(np.median([np.percentile(pixels[labels==i],90,axis=0)
                                        for i in ids],axis=0)).astype(int))

    world=np.array([inverse(centers[i]) for i in bars])
    rows=np.linspace(world[0],world[-1],len(bars))
    if np.max(np.linalg.norm(world-rows,axis=1))>.035:
        return []
    u=radius(width/2)
    if u>160:
        return []
    v=max(1,round(255*height/width))
    bar_color=color(bars)
    if dots:
        offset=np.median([inverse(centers[i]) for i in dots]-world,axis=0)
        bullet=radius(np.median(stats[dots,2:4])/2)
        dot_color=color(dots)
    options=[]
    for thickness in (v,max(1,v-1)):
        parts=[]
        for row in rows:
            if dots:
                parts.append(make('ring',*authored_position(*(row+offset)),bullet,v=1,color=dot_color))
            parts.append(make('bar',*authored_position(*row),u,v=thickness,color=bar_color))
        if serialize(parts).count('=')==1:
            options.append((parts,view))
    return options


def point_baseline(target):
    pixels=np.asarray(target)
    weights=pixels.max(axis=2)
    flat=np.flatnonzero(weights.ravel()>24)
    if len(flat)>MAX_SHAPES:
        flat=flat[np.linspace(0,len(flat)-1,MAX_SHAPES,dtype=int)]
    return [make('point',i%SIZE,i//SIZE,color=pixels[i//SIZE,i%SIZE]) for i in flat] or baseline(target)


def refine(target, renderer, proposals, budget=24, seed=0, camera=Camera(), fixed=False):
    rng=random.Random(seed)
    reference=features(target)
    scored={}

    def consider(shapes, view):
        f=serialize(shapes)
        key=f,view
        if key not in scored:
            render=renderer.render(shapes,view)
            scored[key]=(error(reference,render),len(f.encode('utf-8')),shapes,render,view)

    def strongest():
        return min(scored.values(),key=lambda row:row[:2])

    consider(proposals[0],camera)
    motif_views=(camera,) if fixed else LIST_VIEWS
    for view in motif_views:
        for shapes,view in list_fills(target,view):
            if len(scored)<budget:
                consider(shapes,view)
    views=(camera,) if fixed else (Camera(4,.25),Camera(2,.5))
    for view in views:
        for shapes,view in repeated_fills(target,view):
            if len(scored)<budget:
                consider(shapes,view)
    if not fixed:
        for shapes,view in repeated_fills(target,camera):
            parent,_,child=serialize(shapes).partition('=')
            if len(scored)<budget and ',' not in child and ('u±' in parent or 'v±' in parent):
                consider(shapes,view)
    for shapes in proposals[1:]:
        if len(scored)>=budget:
            break
        view=LIST_VIEWS[0] if not fixed and any(s.kind=='bar' for s in shapes) else camera
        consider(shapes,view)
    if not fixed:
        # Change perspective and compensate scale near the center of the view.
        initial=strongest()[2]
        for view in (Camera(2,.5),Camera(.75,1.333),Camera(1,.9),Camera(1,1.1)):
            if len(scored)>=budget-(2 if budget>=8 else 0):
                break
            consider(initial,view)
    for k in range(budget*4):
        if len(scored)>=budget:
            break
        _,_,parts,_,view=strongest()
        shapes=list(parts)
        if not fixed and k%3==0:
            if rng.random()<.5:
                vp=view.vp*rng.choice((.8,.92,1.08,1.2))
                vu=view.vu*view.vp/vp
            else:
                vp=view.vp
                vu=view.vu*rng.choice((.85,.95,1.05,1.15))
            if .125<=vp<=8 and .125<=vu<=8:
                consider(shapes,Camera(vp,vu))
            continue
        i=rng.randrange(len(shapes))
        if len(shapes)>1 and rng.random()<.18:
            shapes.pop(i)
        else:
            j=rng.choice((0,1,2,3,5,6,7))
            selected=shapes[i]
            value=selected.values()[j]+rng.choice((-8,-4,-2,-1,1,2,4,8))
            if j==2 and len(shapes)>1 and all((s.kind,s.u)==(selected.kind,selected.u) and not s.cutout for s in shapes):
                shapes=[with_value(s,j,value) for s in shapes]
            else:
                shapes[i]=with_value(selected,j,value)
        consider(shapes,view)
    best=strongest()[0]
    return min((row for row in scored.values() if row[0]<=best+TOLERANCE),key=lambda row:(row[1],row[0]))
