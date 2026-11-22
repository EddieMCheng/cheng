"""Fit editable schools of colored, separate fish from illustrated silhouettes."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import product
import math

import cv2
import numpy as np

from circle_orbits import sample
from compare import MAX_ERROR, TOLERANCE, compare_f, error, features, hex_color
from radial_morph import contour_ellipse
from scene import Camera, number, prop, spread_properties

CAMERA=Camera(32,.031)
SCALE=CAMERA.vp*CAMERA.vu*128
RES=25
LOW=np.array([-1.92,-1.02])
FORWARD,SIDE=np.meshgrid(LOW[0]+np.arange(68)/RES,LOW[1]+np.arange(45)/RES)
TAIL_GRID=(np.arange(1.4,1.84,.045),np.arange(.32,.62,.05),np.arange(1.08,1.39,.055))
FIN_GRID=(np.arange(-.34,-.04,.075),np.arange(.64,.97,.055))


@dataclass(frozen=True)
class Fish:
    center: tuple
    major: float
    aspect: float
    angle: float
    body: tuple
    fin: tuple
    eye: tuple
    eye_ink: tuple
    silhouette: np.ndarray


@dataclass(frozen=True)
class Turn:
    center: tuple
    offset: tuple
    path: str
    pivots: tuple = ()


@dataclass(frozen=True)
class School:
    poses: tuple
    aspect: float
    body: tuple
    fin: tuple
    eye: tuple
    eye_ink: tuple
    tail: tuple
    dorsal: tuple
    turn: Turn | None = None


def solid_color(pixels):
    values,counts=np.unique(pixels.reshape(-1,3),axis=0,return_counts=True)
    return tuple(map(int,values[counts.argmax()]))


def measure(pixels,labels,stats,i):
    x,y,w,h,area=map(int,stats[i])
    if not 56<=area<=1400 or min(w,h)<6 or max(w,h)>75:
        return None
    crop=pixels[y:y+h,x:x+w]
    mask=labels[y:y+h,x:x+w]==i
    colors=crop[mask]
    body=solid_color(colors)
    if np.count_nonzero(np.all(colors==body,axis=1))<.25*area:
        return None
    interior=mask & (np.max(abs(crop.astype(np.int16)-body),axis=2)<12)
    contours,_=cv2.findContours(interior.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    contour=max(contours,key=cv2.contourArea)
    if len(contour)<12:
        return None
    center,a,b,direction=contour_ellipse(contour)
    if not 5.5<=a<=28 or not .32<=b/a<=.64:
        return None
    ratio=cv2.contourArea(contour)/(math.pi*a*b)
    if not (.78 if a<9 else .81)<=ratio<=1.12:
        return None
    a,b=a+.43,b+.43
    origin=center+np.array([x+.5,y+.5])
    yy,xx=np.nonzero(mask)
    positions=np.column_stack((xx,yy))-center
    eye_candidates=np.min(colors,axis=1)>=max(119,min(body)+25)
    eye_colors=colors[eye_candidates]
    if not 1<=len(eye_colors)<=max(10,.09*area):
        return None
    weights=(eye_colors.min(axis=1).astype(float)-min(body))**2
    eye=np.average(positions[eye_candidates],axis=0,weights=weights)
    along=np.array([math.cos(direction),math.sin(direction)])
    along*=1 if along@eye>0 else -1
    across=np.array([-along[1],along[0]])
    eye_center=(float(eye@along/a),float(eye@across/a))
    if not .30<eye_center[0]<.76 or abs(eye_center[1])>.29:
        return None
    tail=colors[(positions@along)<-1.08*a]
    if len(tail)<6:
        return None
    fin=solid_color(tail[tail.max(axis=1)>=.88*tail.max()])
    if np.max(abs(np.asarray(fin)-body))<22:
        return None
    possible=mask & (np.max(abs(crop.astype(np.int16)-fin),axis=2)<25)
    fin_mask=np.zeros(pixels.shape[:2],np.float32)
    fin_mask[y:y+h,x:x+w]=possible
    points=origin+a*(FORWARD[...,None]*along+SIDE[...,None]*across)
    silhouette=sample(fin_mask,points)
    eye_peak=paint_eye(eye_colors,body)
    eye_area=max(.57,float(weights.sum()/weights.max()))
    radius=math.sqrt(eye_area/math.pi)/a
    return Fish(tuple(origin),a,b/a,math.atan2(along[0],-along[1])/math.tau,body,fin,
                (*eye_center,max(.075,min(.15,radius))),eye_peak,silhouette)


def paint_eye(values,body):
    intensity=values.astype(np.int16).min(axis=1)-min(body)
    mask=intensity>=np.quantile(intensity,.70)
    return tuple(map(int,np.median(values[mask],axis=0).round()))


def tail_points(length,width,notch):
    return ((-.77,0),(-length,-width),(-notch,0),(-length,width))


def dorsal_points(x,y):
    return ((-.55,-.27),(x,-y),(.33,-.29))


def polygon_fit(observed,inside,kind,curved=False):
    side=FORWARD<-.64 if kind=='tail' else FORWARD>=-.64
    objective=observed*side
    length=objective.sum()
    if length<(15 if kind=='tail' else 12):
        return None
    best=(-1,None)
    grid,make=(TAIL_GRID,tail_points) if kind=='tail' else (FIN_GRID,dorsal_points)
    for shape in product(*grid):
        points=make(*shape)
        fill=np.zeros(observed.shape,np.uint8)
        poly=np.rint((np.asarray(points)-LOW)*RES).astype(np.int32)
        cv2.fillPoly(fill,[poly],1)
        visible=(fill!=0)&~inside&side
        overlap=objective[visible].sum()
        score=overlap*2/(length+visible.sum())
        if score>best[0]:
            best=float(score),points
    # At an oblique heading the small fins have fewer fully colored pixels.
    minimum=(.55 if kind=='tail' else .49)-(.05 if curved else 0)
    return best[1] if best[0]>=minimum else None


def straight_poses(fish):
    centers=np.asarray([f.center for f in fish])
    direction=int(np.argmax(np.ptp(centers,axis=0)))
    order=np.argsort(centers[:,direction])
    fish=[fish[i] for i in order]
    centers=centers[order]
    radii=np.array([f.major for f in fish])
    orientation=np.unwrap(np.array([f.angle for f in fish])*math.tau)/math.tau
    values=np.column_stack((centers,radii,orientation))
    design=np.column_stack((np.ones(len(fish)),np.arange(len(fish))))
    fit=design@np.linalg.lstsq(design,values,rcond=None)[0]
    if np.max(abs(fit-values),axis=0).dot([.3,.3,.4,5.])>1.45 or math.dist(centers[0],centers[-1])<45:
        return None
    if abs(fit[-1,3]-fit[0,3])>.20:
        return None
    return fit


def turn_poses(fish):
    count=len(fish)
    angle=np.array([f.angle for f in fish])%1
    order=np.argsort(angle)
    cuts=np.diff(np.r_[angle[order],angle[order[0]]+1])
    closed=count>=6 and np.max(abs(cuts-1/count))<.024
    order=np.roll(order,-(int(cuts.argmax())+1))
    heading=np.unwrap(angle[order]*math.tau)/math.tau
    if not closed and not .12<=np.ptp(heading)<=.66:
        return None
    fish=[fish[i] for i in order]
    centers=np.asarray([f.center for f in fish])
    locations=centers[:,0]+1j*centers[:,1]
    origin=locations.mean()
    sizes=np.asarray([f.major for f in fish])
    steps=np.linspace(-.5,.5,count)
    mean_heading=heading.mean()
    mean_size=sizes.mean()
    slope=(steps@heading)/(steps@steps)
    growth=(steps@sizes)/(steps@steps)/mean_size
    solutions=[]
    # One v spread controls the turn and rotates a fixed local offset. A u spread
    # scales the body and that offset together, which makes the path widen or tighten.
    ratios=[0.] if closed else [0.,*np.linspace(growth-.065,growth+.065,15)]
    spans=[1-1/count] if closed else np.linspace(max(.12,slope-.034),min(.66,slope+.034),35)
    for span in spans:
        turns=mean_heading+span*steps
        turn_error=abs(turns-heading)
        if turn_error.max()>.018:
            continue
        rotation=np.exp(1j*turns*math.tau)
        for rate in ratios:
            scale=1+rate*steps
            predicted_sizes=scale*mean_size
            size_error=abs(predicted_sizes-sizes)
            if size_error.max()>.90:
                continue
            samples=scale*rotation
            centered=samples-samples.mean()
            # In raster coordinates, rotation multiplies the local x - i*y offset.
            radius=np.vdot(centered,locations-origin)/np.vdot(centered,centered)
            pivot=origin-radius*samples.mean()
            predicted=pivot+radius*samples
            position_error=abs(predicted-locations)
            if (position_error.max()>1.45 or not 22<=abs(radius)<=147 or
                    not (-48<=pivot.real<=304 and -48<=pivot.imag<=304)):
                continue
            score=position_error.mean()+.17*size_error.mean()+3*turn_error.mean()
            if rate:
                score+=.16
            path='orbit' if closed else 'spiral' if rate else 'arc'
            route=Turn((float(pivot.real),float(pivot.imag)),
                       (float(radius.real/mean_size),float(-radius.imag/mean_size)),path)
            poses=np.column_stack((predicted.real,predicted.imag,predicted_sizes,turns))
            solutions.append((float(score),poses,route))
    if not solutions and not closed:
        return fixed_radius_poses(locations,heading,sizes,steps,spans,ratios,growth)
    if not solutions:
        return None
    _,poses,route=min(solutions,key=lambda row:row[0])
    return poses,route


def fixed_radius_poses(locations,heading,sizes,steps,spans,ratios,growth):
    if abs(growth)<.10:
        return None
    origin=locations.mean()
    mean_size=sizes.mean()
    solutions=[]
    for span in spans:
        turns=heading.mean()+span*steps
        heading_error=abs(turns-heading)
        if heading_error.max()>.018:
            continue
        rotation=np.exp(1j*turns*math.tau)
        centered=rotation-rotation.mean()
        radius=np.vdot(centered,locations-origin)/np.vdot(centered,centered)
        center=origin-radius*rotation.mean()
        ideal=center+radius*rotation
        # Require evidence for a circle before fitting the compensating translation.
        if (abs(ideal-locations).max()>1.45 or not 22<=abs(radius)<=147 or
                not (-48<=center.real<=304 and -48<=center.imag<=304)):
            continue
        for rate in ratios:
            if not rate:
                continue
            scale=1+rate*steps
            predicted_sizes=scale*mean_size
            size_error=abs(predicted_sizes-sizes)
            if size_error.max()>.90:
                continue
            # x and y can spread independently while v rotates the scaled fish.
            basis=np.column_stack((np.ones(len(steps)),steps,rotation*scale))
            intercept,drift,offset=np.linalg.lstsq(basis,locations,rcond=None)[0]
            positions=intercept+steps*drift+offset*rotation*scale
            error=abs(positions-locations)
            if (error.max()>1.45 or abs(positions-ideal).max()>1.55 or
                    abs(drift)>.60*abs(radius)):
                continue
            pivots=tuple((float(p.real),float(p.imag)) for p in intercept+steps[[0,-1]]*drift)
            route=Turn((float(center.real),float(center.imag)),
                       (float(offset.real/mean_size),float(-offset.imag/mean_size)),
                       'fixed-radius',pivots)
            poses=np.column_stack((positions.real,positions.imag,predicted_sizes,turns))
            score=error.mean()+.17*size_error.mean()+3*heading_error.mean()
            solutions.append((float(score),poses,route))
    if not solutions:
        return None
    _,poses,route=min(solutions,key=lambda item:item[0])
    return poses,route


def school(fish):
    radii=[f.major for f in fish]
    if max(radii)/min(radii)>1.85:
        return None
    fit=straight_poses(fish)
    route=None
    if fit is None:
        curve=turn_poses(fish)
        if curve is None:
            return None
        fit,route=curve
    aspect=float(np.median([f.aspect for f in fish]))
    fin=tuple(map(int,np.median([f.fin for f in fish],axis=0).round()))
    if any(np.max(abs(np.asarray(f.fin)-fin))>27 for f in fish):
        return None
    observed=np.mean([f.silhouette for f in fish],axis=0)
    inside=FORWARD**2+(SIDE/aspect)**2<=1
    tail=polygon_fit(observed,inside,'tail',route is not None)
    dorsal=polygon_fit(observed,inside,'dorsal',route is not None)
    if tail is None or dorsal is None:
        return None
    eye=tuple(np.median([f.eye for f in fish],axis=0))
    eye_ink=tuple(map(int,np.median([f.eye_ink for f in fish],axis=0).round()))
    poses=tuple(tuple(map(float,row)) for row in fit)
    return School(poses,aspect,fish[0].body,fin,eye,eye_ink,tail,dorsal,route)


def detect(pixels):
    gray=pixels.max(axis=2)
    light=(gray>max(23,.12*gray.max())).astype(np.uint8)
    _,labels,stats,_=cv2.connectedComponentsWithStats(light)
    if not 4<=len(stats)-1<=28:
        return ()
    palettes=defaultdict(list)
    used=0
    for i in range(1,len(stats)):
        if (f:=measure(pixels,labels,stats,i)) is not None:
            palettes[f.body].append(f)
            used+=int(stats[i,-1])
    if used<.93*light.sum():
        return ()
    groups=[]
    for group in palettes.values():
        group.sort(key=lambda f:f.center[1])
        cuts=[0]
        for i,(a,b) in enumerate(zip(group,group[1:]),1):
            if b.center[1]-a.center[1]>40:
                cuts.append(i)
        if len(cuts)>1 and 4<=len(group)<=12 and (whole:=school(group)) is not None:
            groups.append(whole)
            continue
        for start,stop in zip(cuts,cuts[1:]+[len(group)],strict=True):
            if not 4<=stop-start<=12 or (fit:=school(group[start:stop])) is None:
                return ()
            groups.append(fit)
    return tuple(groups) if 1<=len(groups)<=3 else ()


def tint(levels):
    return ''.join(prop(c,v,default=1) for c,v in zip('rgb',levels,strict=True))


def serialize(schools,precision=2,geometry=3,point_eyes=False):
    library=[]
    shapes={}
    parents=[]

    def polygon(points):
        coordinates=tuple((round(side,geometry),round(forward,geometry)) for forward,side in points)
        if geometry==2:
            # The stems of two schools can reference one fin if their vertices agree to about a pixel.
            for known,form in shapes.items():
                if len(known)==len(coordinates) and np.max(abs(np.array(known)-coordinates))<.095:
                    return form
        if coordinates not in shapes:
            names='ABCDEFGHIJKLMNOPQRSTUVWXYZ'[len(library):len(library)+len(coordinates)]
            library.extend(name+prop('x',x)+prop('y',y) for name,(x,y) in zip(names,coordinates,strict=True))
            half=len(points)/(2*(len(points)-1))
            shapes[coordinates]=f'{names[0]}→{names[-1]}*-{len(points)}'+prop('d',half,half)+'*7a'
        return shapes[coordinates]

    for index,s in enumerate(schools,1):
        x,y,u,v=np.asarray(s.poses).T
        offset=(0.,0.)
        if s.turn:
            start,end=s.turn.pivots or (s.turn.center,s.turn.center)
            x,y=np.linspace(start,end,len(u)).T
            offset=s.turn.offset
        positions=np.column_stack(((x-128)/SCALE,(128-y)/SCALE,u/SCALE,v-round(v.mean())))
        root=spread_properties('xyuv',positions)

        def shifted(points):
            return tuple((ahead+offset[1],side+offset[0]) for ahead,side in points)

        # Trim the hidden base of the fins to reduce additive overlap with the body.
        tail=polygon(shifted(((-.955,0),*s.tail[1:])))
        edge=lambda pt:(pt[0],min(pt[1],-s.aspect*math.sqrt(1-pt[0]**2)+.027))
        dorsal=polygon(shifted((edge(s.dorsal[0]),s.dorsal[1],edge(s.dorsal[2]))))
        tilt=round(math.acos(s.aspect)/math.tau,geometry)
        # Interpolated children get RGB from their named endpoints and from the parent.
        # Keep the fin endpoints white and compensate the other children for that parent color.
        fin=np.maximum(.004,np.round(np.array(s.fin)/255,precision))
        body_rgb=np.round(np.array(s.body)/(255*fin),precision)
        body_pos=prop('x',round(offset[0],geometry))+prop('y',round(offset[1],geometry))
        body='body*-32'+body_pos+'*u*v±.5'+prop('w',tilt)+'*7a'+tint(body_rgb)
        eye_x,eye_y,r=s.eye[1],s.eye[0],s.eye[2]
        eye_rgb=np.round(np.maximum(0,np.array(s.eye_ink)/(255*fin)-body_rgb),precision)
        eye_pos=prop('x',round(eye_x+offset[0],geometry))+prop('y',round(eye_y+offset[1],geometry))
        eye_size='' if point_eyes else '*-12'+prop('u',round(r,geometry))+'*v±.5*7a'
        eye='eye'+eye_pos+eye_size+tint(eye_rgb)
        parents.append(f'Shoal{index}*-{len(x)}'+root+tint(fin)+'='+body+'+'+tail+'+'+dorsal+'+'+eye)
    return ','.join(['Lib*0='+'+'.join(library),*parents])


def vector(schools,short=False,shared=True,around=False):
    def fmt(x):
        return number(round(x,2 if short else 3))

    def color(ink):
        return '#'+''.join(f'{round(v/17):x}' for v in ink) if short else hex_color(ink)

    nodes=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">']
    for i,s in enumerate(schools):
        path=''.join('M'+' '.join(f'{fmt(x)} {fmt(y)}' for x,y in points)+'z'
                     for points in (s.tail,s.dorsal))
        fish=(f'<path fill="{color(s.fin)}" d="{path}"/>'
              f'<ellipse rx="1" ry="{fmt(s.aspect)}" fill="{color(s.body)}"/>'
              f'<circle cx="{fmt(s.eye[0])}" cy="{fmt(s.eye[1])}" r="{fmt(s.eye[2])}" fill="{color(s.eye_ink)}"/>')
        if around and s.turn:
            x,y=s.turn.offset
            cx,cy=s.turn.center
            child_transform=f'translate({fmt(x)} {fmt(-y)}) rotate(-90)'
            translation=''
            if s.turn.pivots:
                pos=np.array(s.poses)
                displacement=((pos[:,0]-cx)+1j*(pos[:,1]-cy))*np.exp(-1j*pos[:,3]*math.tau)
                radius=displacement.mean()
                translation=f' translate({fmt(radius.real)} {fmt(radius.imag)})'
                child_transform='rotate(-90)'
            nodes.append(f'<defs><g id="f{i}" transform="{child_transform}">{fish}</g></defs>')
            center=f'translate({fmt(cx)} {fmt(cy)})'
            circle=s.turn.path in ('arc','orbit')
            if circle:
                center+=f' scale({fmt(s.poses[0][2])})'
            nodes.append(f'<g transform="{center}">')
            for _,_,u,v in s.poses:
                transform=f'rotate({fmt((360*v+180)%360-180)})'+translation
                if not circle:
                    transform+=f' scale({fmt(u)})'
                nodes.append(f'<use href="#f{i}" transform="{transform}"/>')
            nodes.append('</g>')
            continue
        if shared:
            nodes.append(f'<defs><g id="f{i}">{fish}</g></defs>')
        for x,y,u,v in s.poses:
            transform=f'translate({fmt(x)} {fmt(y)}) rotate({fmt(360*v-90)}) scale({fmt(u)})'
            nodes.append(f'<use href="#f{i}" transform="{transform}"/>' if shared else
                         f'<g transform="{transform}">{fish}</g>')
    return (''.join(nodes)+'</svg>').encode()


def fit(target,renderer,path,budget):
    if budget<1 or not (schools:=detect(np.asarray(target))):
        return None,0
    vectors=[('fish-shared',vector(schools)),('fish-compact',vector(schools,True)),
             ('fish-flat',vector(schools,True,False))]
    if any(s.turn for s in schools):
        vectors.append(('fish-center-rotation',vector(schools,True,around=True)))
    reference=features(target)
    candidates=[]
    small_eyes=all(.7<=s.eye[2]*p[2]<=1.65 for s in schools for p in s.poses)
    trials=[(1,2,True)] if small_eyes else [(2,2,False)]
    for precision,geometry,points in (*trials,(1,2,False),(2,3,False)):
        f=serialize(schools,precision,geometry,points)
        if any(f==existing[2] for existing in candidates):
            continue
        render=renderer.render_f(f,CAMERA)
        candidates.append((error(reference,render),len(f.encode()),f,render))
        if len(candidates)==budget:
            break
    best=min(row[0] for row in candidates)
    candidates.sort(key=lambda row:(row[0]>min(best+TOLERANCE,MAX_ERROR),row[1],row[0]))
    parents=[dict(kind='fish-school',copies=len(s.poses),children=4,pose=s.poses,
                  aspect=s.aspect,tail=s.tail,dorsal=s.dorsal,eye=s.eye,
                  inks=[s.body,s.fin,s.eye_ink],
                  path=s.turn.path if s.turn else 'line') for s in schools]
    for s,item in zip(schools,parents,strict=True):
        if s.turn:
            item.update(center=s.turn.center,offset=s.turn.offset)
            if s.turn.pivots:
                item['pivot_endpoints']=s.turn.pivots
    outcome=None
    for _,_,f,render in candidates:
        report=compare_f(target,render,f,renderer,path,geometry=vectors)
        if outcome is None or report['accepted']:
            outcome=f,render,parents,report
        if report['accepted']:
            break
    return outcome,len(candidates)
