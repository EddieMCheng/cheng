"""Recover full radial diagrams with separate editable rings, marks and accents."""
from dataclasses import dataclass
import math
import re

import cv2
import numpy as np

from circle_orbits import sample
from compare import MAX_ERROR, TOLERANCE, compare_f, error, features, hex_color
from radial_morph import find_bands, fit_band, progression, wrap
from scene import Camera, number, prop

CAMERA = Camera(32, .031)
SCALE = CAMERA.vp*CAMERA.vu*128
AXES = np.arange(360)*math.tau/360
RAYS = np.stack((np.sin(AXES), -np.cos(AXES)), axis=-1)
STEPS = (6, 8, 10, 12, 16, 18, 20, 24, 30, 32, 36, 40, 48, 60)


@dataclass(frozen=True)
class Part:
    kind: str
    shape: tuple
    ink: tuple
    count: int = 1
    turn: float = 0


def unit(turn):
    return np.array((math.sin(turn*math.tau), -math.cos(turn*math.tau)))


def color(values):
    colors = np.asarray(values).reshape(-1, 3)
    strength = colors.max(axis=1)
    top = colors[strength >= np.quantile(strength, .8)]
    return tuple(int(v) for v in np.median(top, axis=0).round())


def intervals(mask):
    transitions = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return zip(transitions[::2], transitions[1::2], strict=True)


def rings(pixels, origin, extent):
    gray = pixels.max(axis=2).astype(np.float32)
    radii = np.arange(2, min(125, extent+4), .5)
    center = origin
    positions = radii[:, None, None]*RAYS[::3]

    def profile(point):
        return np.quantile(sample(gray, point+positions), .24, axis=1)

    def merit(values):
        outer = values[radii > extent*.72]
        return float(np.sum(outer**2))

    current = profile(center)
    for step in (1.2, .55):
        for direction in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            proposal = center+step*np.array(direction)
            values = profile(proposal)
            if merit(values) > merit(current):
                center, current = proposal, values
    minimum = max(20, .09*gray.max())
    result = []
    for lo, hi in intervals(current > minimum):
        plate = lo==0 and radii[hi-1] >= extent*.8
        if plate:
            level = np.median(current[(radii>=extent*.41)&(radii<=extent*.69)])
        else:
            level = current[lo:hi].max()
        half = float(level)*.48
        middle = np.flatnonzero(current[lo:hi]>half)
        hi,lo=lo+middle[-1]+1,lo+middle[0]
        r0, r1 = radii[lo]-.25, radii[hi-1]+.25
        if r1-r0 < .7:
            continue
        if lo == 0 and r1 < extent*.18:
            kind = 'radial-hub'
            radius = r1
            width = 0
        elif lo == 0 and r1 >= extent*.8:
            kind = 'radial-face'
            radius = r1
            width = 0
        elif r0 > extent*.58 and .8 <= r1-r0 <= 25:
            kind = 'radial-rim'
            radius = (r0+r1)/2
            width = r1-r0
        else:
            continue
        locations = center + (max(1, radius*.68) if not width else radius)*RAYS[::3]
        xy = np.clip(np.rint(locations-.5).astype(int), 0, 255)
        samples = pixels[xy[:, 1], xy[:, 0]]
        # Bright details can cross the sampling radius without changing the base paint.
        ink = tuple(map(int, np.median(samples, axis=0).round())) if plate else color(samples)
        if kind=='radial-hub':
            interior=center+radii[radii<radius*.76,None,None]*RAYS[None,::6,:]
            if not len(interior):
                continue
            ix,iy=np.clip(np.rint(interior-.5).astype(int),0,255).reshape(-1,2).T
            if (np.max(abs(pixels[iy,ix].astype(float)-ink),axis=1)<47).mean()<.72:
                continue
        result.append(Part(kind, (radius, width, 0., 0.), ink))
    return center, result


def mark_bands(pixels, mask, center, extent):
    _, labels, stats, centers = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    rr = np.linalg.norm(centers-center+.5, axis=1)
    ids = [i for i,s in enumerate(stats[1:], 1) if 1 <= s[4] <= 340 and max(s[2:4]) <= 32
           and rr[i] >= .51*extent]
    ordered = sorted(ids,key=lambda i:rr[i])
    groups = np.split(ordered, np.flatnonzero(np.diff(rr[ordered])>2.6)+1) if ordered else []
    bands, claimed = [], set()
    for group in groups:
        if not 6 <= len(group) <= 70 or np.ptp(rr[group])>5.5:
            continue
        vectors = centers[group]+.5-center
        phases = np.arctan2(vectors[:,0], -vectors[:,1])/math.tau
        for n in sorted(set((*STEPS, len(group)))):
            if len(group) > n or len(group) < .77*n:
                continue
            moment = np.exp(1j*math.tau*phases*n).mean()
            if abs(moment) < .86:
                continue
            turn = np.angle(moment)/(math.tau*n)
            slots = np.rint((phases-turn)*n).astype(int)%n
            if len(set(slots))!=len(group):
                continue
            missing = sorted(set(range(n))-set(slots))
            if missing:
                # A wider mark from another band may already occupy a missing slot.
                plane = np.stack([unit(turn+j/n) for j in missing])
                present = sample(mask.astype(np.float32), center+plane[:,None,:]*np.median(rr[group]))
                if present.min()<.66:
                    continue
            lengths, inks = [], []
            for idx, phase in zip(group,phases,strict=True):
                x,y,w,h,_ = stats[idx]
                area = labels[y:y+h,x:x+w]==idx
                yy,xx = np.nonzero(area)
                xy = np.column_stack((xx+x+.5,yy+y+.5))-center
                direction = unit(phase)
                on = xy@direction
                across = xy@np.array((-direction[1],direction[0]))
                lengths.append((on.min()-.47,on.max()+.47,np.ptp(across)+.94))
                inks.append(color(pixels[yy+y,xx+x]))
            lo,hi,w = np.median(lengths,axis=0)
            if hi-lo > 29 or w>12:
                continue
            bands.append(Part('radial-ticks', (float(lo),float(hi),float(w)),
                              tuple(int(v) for v in np.median(inks,axis=0)), n, float(turn)))
            claimed.update(group)
            break
    return bands, np.isin(labels,list(claimed))


def hands(pixels, residual, center, extent, hub):
    result = []
    radius = np.arange(max(hub+1, 6), .94*extent)
    locations = center+RAYS[:,None,:]*radius[None,:,None]
    if len(radius)<20:
        return result, residual
    binary = residual.copy()
    x,y = np.meshgrid(np.arange(256)+.5-center[0],np.arange(256)+.5-center[1])
    for _ in range(3):
        profile = sample(cv2.GaussianBlur(binary.astype(np.float32),(0,0),.6), locations)
        active = profile > .42
        accumulated = np.cumsum(active,axis=1)
        lengths = np.arange(1,len(radius)+1)
        # A real hand holds support from near the hub through its endpoint.
        gaps = np.cumsum(~active,axis=1)
        interrupted = np.zeros_like(active)
        interrupted[:, 4:] = (gaps[:,4:]-gaps[:,:-4])==4
        possible = (accumulated/lengths >= .72) & active & (np.cumsum(interrupted,axis=1)==0)
        lengths_by_angle = np.max(possible*lengths,axis=1)
        i = int(lengths_by_angle.argmax())
        end = int(lengths_by_angle[i])
        if end<14:
            break
        sector = (i+np.arange(-8,9))%360
        active_angles = sector[lengths_by_angle[sector]>=end-2]
        turn = float(np.angle(np.exp(1j*AXES[active_angles]).mean())/math.tau)
        forward = radius[end-1]+.7
        if forward<.30*extent:
            break
        direction = unit(turn)
        normal = (-direction[1],direction[0])
        across = x*normal[0]+y*normal[1]
        along = x*direction[0]+y*direction[1]
        shaft = binary & (along>.40*forward) & (along<.83*forward) & (abs(across)<14)
        wide = across[shaft]
        if len(wide)<8:
            break
        left,right=np.quantile(wide,(.085,.915))
        width = min(25, float(right-left)+1.2)
        paint = color(pixels[shaft & (abs(across)<width*.6)])
        back = min(29, .45*forward)
        along_back = -np.arange(min(back,max(2.,hub+.5)),back,.8)
        if not len(along_back):
            along_back=np.array([0.])
        tail = sample(binary.astype(np.float32), (center+along_back[:,None]*direction)[None])[0]
        gaps = np.flatnonzero(tail < .45)
        start = float(along_back[gaps[0]-1]) if len(gaps) and gaps[0]>1 else 0.
        if len(tail) and np.mean(tail)>.87:
            start = -float(back)
        support = (abs(across)<width/2+1.1) & (along>=start-1.4) & (along<=forward+1.5)
        binary &= ~support
        result.append(Part('radial-hand',(start,float(forward),width),paint,1,turn))
    return result,binary


def accents(pixels, mask, center, extent):
    _, labels, stats, centers = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    result = []
    for i,(x,y,w,h,area) in enumerate(stats[1:], 1):
        if not 5<=min(w,h)<=29 or max(w,h)/min(w,h)>1.27 or area<13:
            continue
        position=centers[i]+.5
        displacement=position-center
        if not .19*extent<np.linalg.norm(displacement)<.84*extent:
            continue
        radius=(w+h)/4
        width=0.
        ix,iy=np.rint(position-.5).astype(int)
        if not mask[iy,ix]:
            width=float(radius-math.sqrt(max(0,radius**2-area/math.pi)))
            if not 1<=width<=radius*.7:
                continue
            radius-=width/2
        elif area < .63*math.pi*radius**2:
            continue
        result.append(Part('radial-accent',(radius,width,*displacement),color(pixels[labels==i])))
    return result[:2]


def attached_accents(pixels, residual, center, extent):
    for plane,ink in paint_layers(pixels,residual):
        if not 130<plane.sum()<3200:
            continue
        image=cv2.GaussianBlur(plane.astype(np.uint8)*255,(5,5),.72)
        circles=cv2.HoughCircles(image,cv2.HOUGH_GRADIENT,1,14,param1=60,param2=13,
                                minRadius=4,maxRadius=17)
        if circles is None:
            continue
        for x,y,r in circles.reshape(-1,3)[:8]:
            point=np.array([x+.5,y+.5])
            d=np.linalg.norm(point-center)
            if not .54*extent<d<.92*extent:
                continue
            radii=np.arange(max(2,r-4),r+4,.5)
            field=plane.astype(np.float32)
            strength=np.quantile(sample(field,point+radii[:,None,None]*RAYS[::3]),.22,axis=1)
            if strength.max()<.62 or sample(field,point[None,None,:]).item()>.56:
                continue
            lo,hi=max(intervals(strength>.53),key=lambda band:band[1]-band[0])
            radius=(radii[lo]+radii[hi-1])/2
            width=radii[hi-1]-radii[lo]+.5
            if width<1 or width>=radius*.8:
                continue
            yy,xx=np.ogrid[:256,:256]
            strip=abs(np.hypot(xx+.5-point[0],yy+.5-point[1])-radius)<width/2+.9
            return [Part('radial-accent',(radius,width,*(point-center)),ink)], residual & ~(strip & plane)
    return [],residual


def detect_dial(pixels, center, base, extent):
    gray=pixels.max(axis=2).astype(np.float32)
    y,x=np.ogrid[:256,:256]
    distance=np.hypot(x+.5-center[0],y+.5-center[1])
    minimum=max(24,float(gray.max())*.16)
    remaining=gray>minimum
    hub=0.
    for part in base:
        r,w,*_=part.shape
        if part.kind=='radial-face':
            inside=distance<r+.5
            remaining[inside] &= gray[inside]>max(part.ink)+15
            remaining[abs(distance-r)<1.15]=False
        elif w:
            remaining[abs(distance-r)<=w/2+.8]=False
        else:
            hub=r
    tick_mask=remaining & (distance>hub+2)
    ticks,used=mark_bands(pixels,tick_mask,center,extent)
    left=remaining & ~used
    coupled,left=attached_accents(pixels,left,center,extent) if ticks else ([],left)
    limbs=[]
    for plane,_ in paint_layers(pixels,left):
        if len(limbs)>=3 or plane.sum()>2800:
            break
        proposed,rest=hands(pixels,plane,center,extent,hub)
        if proposed:
            limbs.extend(proposed[:3-len(limbs)])
            left &= ~(plane & ~rest)
    if len(limbs)<3:
        other,left=hands(pixels,left,center,extent,hub)
        limbs.extend(other[:3-len(limbs)])
    left[distance<hub+1.5]=False
    parts=base+ticks+limbs+coupled+accents(pixels,left,center,extent)
    if (len(limbs)>=2 and base) or (ticks and limbs and base):
        return parts
    return None


def paint_layers(pixels, allowed):
    hsv=cv2.cvtColor(pixels,cv2.COLOR_RGB2HSV)
    hue,sat,value=np.moveaxis(hsv,-1,0)
    pool=allowed & (sat>=49) & (value>=25)
    for _ in range(6):
        counts=np.bincount(hue[pool],minlength=180)
        score=sum(np.roll(counts,j) for j in range(-4,5))
        peak=score.argmax()
        if score[peak]<90:
            return
        delta=abs((hue.astype(int)-peak+90)%180-90)
        mask=pool & (delta<=7)
        pool &= ~mask
        if np.count_nonzero(mask)>=90:
            yield mask,color(pixels[mask])


def orb_axes(turn, count):
    phase=turn*math.tau+np.arange(count)*math.tau/count
    outward=np.stack((np.sin(phase),-np.cos(phase)),axis=1)
    return outward,np.stack((-outward[:,1],outward[:,0]),axis=1)


def ellipse_band(mask, center, ink):
    y,x=np.nonzero(mask)
    xy=np.column_stack((x+.5,y+.5))-center
    radii=np.linalg.norm(xy,axis=1)
    edge=np.quantile(radii,.994)
    if not 21<edge<124:
        return None
    turns=np.arctan2(xy[:,0],-xy[:,1])/math.tau
    strongest=turns[radii>edge*.78]
    patterns=sorted(((abs(moment),n,np.angle(moment)/(math.tau*n)) for n in range(4,19)
                      if abs(moment:=np.exp(1j*math.tau*strongest*n).mean())>.13),
                     reverse=True)[:4]
    if not patterns:
        return None
    field=cv2.GaussianBlur(mask.astype(np.float32),(0,0),1.15)
    fine=cv2.GaussianBlur(mask.astype(np.float32),(0,0),.62)
    filled=np.quantile(cv2.distanceTransform(mask.astype(np.uint8),cv2.DIST_L2,5)[mask],.88)>3.45
    cs,sn=np.cos(AXES[::6]),np.sin(AXES[::6])

    def measure(state,n,field):
        offset,long,short,turn=state
        outside,side=orb_axes(turn,n)
        if filled:
            cs0=np.tile(cs,3)*np.repeat((.28,.57,.87),len(cs))
            sn0=np.tile(sn,3)*np.repeat((.28,.57,.87),len(sn))
        else:
            cs0,sn0=cs,sn
        points=center+(offset+long*cs0)[None,:,None]*outside[:,None,:]+(short*sn0)[None,:,None]*side[:,None,:]
        values=sample(field,points).mean(axis=1)
        return float(.62*np.mean(values)+.38*np.quantile(values,.18))

    best=None
    for _,n,phase in patterns:
        for dist in (.23,.33,.43,.5,.57,.63,.70,.76,.82):
            for width in (.10,.145,.19,.23,.28,.34,.41):
                d=edge*dist
                a=edge-d
                b=width*edge
                if b>a*1.05:
                    continue
                state=(d,a,b,phase)
                value=measure(state,n,field)
                if best is None or value>best[0]:
                    best=(value,state,n)
    if best is None:
        return None
    _,state,n=best
    value=measure(state,n,fine)
    for step in (2.7,1.15,.47):
        for axis in range(4):
            for sign in (-1,1):
                draft=list(state)
                draft[axis]+=step*sign/(edge*math.tau if axis==3 else 1)
                if min(draft[:3])<2 or draft[2]>draft[1]*1.15:
                    continue
                test=measure(draft,n,fine)
                if test>value:
                    value,state=test,tuple(draft)
    offset,a,b,turn=state
    if value<(.79 if filled else .53) or b>a:
        return None
    outline=np.zeros_like(mask,dtype=np.uint8)
    outside,_=orb_axes(turn,n)
    for i,(x0,y0) in enumerate(center+offset*outside):
        p=tuple(np.rint((np.array([x0,y0])-.5)*16).astype(int))
        axes=(round(b*16),round(a*16))
        cv2.ellipse(outline,p,axes,(turn+i/n)*360,0,360,1,-1 if filled else 4,shift=4)
    if np.count_nonzero(mask & (outline!=0))<.72*np.count_nonzero(mask):
        return None
    width=0 if filled else float(np.clip(mask.sum()/(n*math.pi*(a+b)),1,4.4))
    return Part('radial-petals',(offset,a,b,width),ink,n,float(turn))


def chord_band(mask, center, ink):
    raw=cv2.HoughLinesP(mask.astype(np.uint8),1,math.pi/360,16,minLineLength=26,maxLineGap=6)
    if raw is None:
        return None
    field=cv2.GaussianBlur(mask.astype(np.float32),(0,0),.72)
    sections=np.linspace(0,1,80)
    best=None
    for line in raw.reshape(-1,4)[:46]:
        a,b=line.reshape(2,2)+.5-center
        if np.linalg.norm(a-b)<33:
            continue
        for n in (5,6,8,10,12,16):
            turns=np.arange(n)*math.tau/n
            basis=np.stack((np.sin(turns),-np.cos(turns)),axis=1)
            orth=np.stack((-basis[:,1],basis[:,0]),axis=1)
            curve=a+sections[:,None]*(b-a)
            points=center+curve[None,:,0,None]*orth[:,None,:]-curve[None,:,1,None]*basis[:,None,:]
            scores=sample(field,points).mean(axis=1)
            if scores.min()<.48 or scores.mean()<.59:
                continue
            drawn=np.zeros_like(mask,dtype=np.uint8)
            for p,q in points[:,[0,-1],:]:
                cv2.line(drawn,np.rint(p-.5).astype(int),np.rint(q-.5).astype(int),1,3)
            covered=np.count_nonzero(mask & (drawn!=0))
            selection=(covered,-n,float(scores.mean()))
            if best is None or selection>best[0]:
                best=selection,a,b,n
    if best is None or best[0][0]<.73*np.count_nonzero(mask):
        return None
    _,a,b,n=best
    return Part('radial-chords',(*a,*b,float(np.clip(mask.sum()/(n*np.linalg.norm(b-a)),1,3.8))),ink,n)


def detect_rosette(pixels, center, base):
    gray=pixels.max(axis=2)
    y,x=np.ogrid[:256,:256]
    distance=np.hypot(x+.5-center[0],y+.5-center[1])
    mask=gray>max(22,gray.max()*.12)
    for part in base:
        r,w,*_=part.shape
        if w:
            mask[abs(distance-r)<w/2+.6]=0
        else:
            mask[distance<=r+.5]=0
    bands=[]
    for plane,ink in paint_layers(pixels,mask):
        area=plane.sum()
        if area>9000:
            continue
        shape=ellipse_band(plane,center,ink) or chord_band(plane,center,ink)
        if shape:
            bands.append(shape)
    if len(bands)>=2:
        return base+bands
    return None


def detect_morph(pixels, center, base, extent, decoder=fit_band):
    y,x=np.ogrid[:256,:256]
    distance=np.hypot(x+.5-center[0],y+.5-center[1])
    signal=pixels.max(axis=2).astype(np.float32)
    for part in base:
        r,w,*_=part.shape
        if part.kind=='radial-face':
            face=pixels.astype(np.float32)-part.ink
            signal=np.where(distance<r+.5,np.maximum(0,face.max(axis=2)),signal)
            signal[abs(distance-r)<1.2]=0
        elif w:
            signal[abs(distance-r)<w/2+1]=0
        else:
            signal[distance<r+.9]=0
    peak=signal.max()
    remaining=signal>max(13,.11*peak)
    bands,resolved=find_bands(pixels,signal,remaining,center,extent,decoder)
    if not bands:
        # A few antialiased edge pixels can connect otherwise separate petals.
        for threshold in (.30,.48):
            bands,resolved=find_bands(pixels,signal,signal>threshold*peak,center,extent,decoder)
            if bands:
                resolved=cv2.dilate(resolved.astype(np.uint8),np.ones((3,3),np.uint8))!=0
                break
        else:
            return None
    ticks,used=mark_bands(pixels,remaining & ~resolved,center,extent)
    resolved|=used
    spots=accents(pixels,remaining & ~resolved,center,extent)
    for spot in spots:
        r,w,dx,dy=spot.shape
        resolved|=np.hypot(x+.5-center[0]-dx,y+.5-center[1]-dy)<=r+w/2+1
    # A full scene still needs to explain the detail outside the frame and face.
    if np.count_nonzero(remaining & ~resolved)>.18*np.count_nonzero(remaining):
        return None
    morphs=[Part('radial-morph',(b.mode,b.start,b.end,b.stroke),(255,255,255),b.count,b.first) for b in bands]
    return base+ticks+spots+morphs


def detect(pixels, decoder=fit_band):
    gray=pixels.max(axis=2)
    y,x=np.nonzero(gray>max(18,gray.max()*.09))
    if len(x)<380:
        return None
    w,h=np.ptp(x)+1,np.ptp(y)+1
    if min(w,h)<110 or not .82<w/h<1.22:
        return None
    origin=(np.array([x.min()+x.max(),y.min()+y.max()])+1)/2
    extent=(w+h)/4
    center,base=rings(pixels,origin,extent)
    if not base:
        return None
    morph=detect_morph(pixels,center,base,extent,decoder)
    if morph:
        return center,morph
    dial=detect_dial(pixels,center,base,extent)
    if dial:
        return center,dial
    petals=detect_rosette(pixels,center,base)
    if petals:
        return center,petals
    return None


def position(x, y):
    return prop('x', x/SCALE)+prop('y', -y/SCALE)


def local_y(distance):
    return prop('y', distance/SCALE)


def ink_props(ink, gain, precision=2):
    return ''.join(prop(c,round(float(v)*gain/255,precision),default=1) for c,v in zip('rgb',ink,strict=True))


def spin(turn, count):
    if count==1:
        return prop('v',turn)
    phase=(turn+(.5/count if count%2 else 0)+.5/count)%(1/count)-.5/count
    return prop('v',phase,.5) if abs(phase)>=.0005 else '*v±.5'


def disc(radius, dx, dy, name, cut=False):
    if radius<=1.18 and not cut:
        return name+position(dx,dy)
    return (f'-{max(20,min(120,round(5*math.sqrt(radius))))}{name}'+position(dx,dy)
            +prop('u',radius/SCALE)+'*v±.5'+('*-7a' if cut else '*7a'))


def line_points(a,b,count,name,line):
    # Negative lengths sample j/n from 0 through (n-1)/n.
    end=np.asarray(b)
    start=np.asarray(a)
    spread=(end-start)*count/(2*(count-1))
    middle=start+spread
    return (f'-{count}{name}'+prop('x',middle[0]/SCALE,spread[0]/SCALE)
            +prop('y',-middle[1]/SCALE,-spread[1]/SCALE)+('*2a' if line else ''))


def radial_bar(lo,hi,width,mode):
    half=(hi-lo)/2
    if half<=width*.59:
        return disc((hi-lo+width)/4,0,-(lo+hi)/2,'K')
    if width<1.45 and mode:
        return line_points((0,-lo),(0,-hi),2,'K',True)
    if width<2.15:
        lo,hi=lo+.35,hi-.35
        return line_points((0,-lo),(0,-hi),max(2,round(hi-lo)*2),'K',False)
    return ('-4K'+local_y((lo+hi)/2)+prop('u',math.sqrt(2)*half/SCALE)+'*.125v±.5'
            +prop('w',math.acos(min(1,width/(2*half)))/math.tau)+'*7a')


def scene_parts(parts):
    order={'radial-hub':0,'radial-accent':1,'radial-hand':2,'radial-ticks':3,
           'radial-petals':4,'radial-chords':4,'radial-morph':4,'radial-rim':5,'radial-face':6}

    def depth(part):
        if part.kind=='radial-hand':
            return -part.shape[1]
        if part.kind=='radial-morph':
            return part.shape[1][0]
        return part.shape[0]

    return sorted(parts,key=lambda p:(order[p.kind],depth(p)))


def parent_parts(parts):
    owners={}
    for part in parts:
        if part.kind not in ('radial-hub','radial-accent') or 0<part.shape[1]<3.4:
            continue
        radius,width,dx,dy=part.shape
        for hand in parts:
            if hand.kind!='radial-hand' or max(abs(a-b) for a,b in zip(part.ink,hand.ink))>4:
                continue
            axis=unit(hand.turn)
            orth=(-axis[1],axis[0])
            x=float(np.dot((dx,dy),orth))
            y=-float(np.dot((dx,dy),axis))
            if abs(x)<=2.5:
                if abs(x)<.65:
                    x=0.
                owners[part]=(hand,Part(part.kind,(radius,width,x,y),part.ink))
                break
    return [(p,[local for owner,local in owners.values() if owner==p]) for p in scene_parts(parts) if p not in owners]


def solid_ring(radius,w,x,y,width_scale,first='K',second='L'):
    return disc(radius-w/2*width_scale,x,y,first,True)+'+'+disc(radius+w/2*width_scale,x,y,second)


def morph_form(part,name,origin,face,mode,density,brightness,precision):
    sequence,start,end,stroke=part.shape
    before,after='m'+name,'n'+name
    gain=brightness if stroke and not mode else 1
    ink=np.asarray([start[3:],end[3:]])
    if face is not None:
        ink=np.maximum(0,ink-face)
    paint=np.round(ink*gain/255,precision)
    common=paint[0]==paint[1]
    parent_tint=''.join(prop(c,v,default=1) for c,v in zip('rgb',np.where(common,paint[0],1),strict=True))
    child_tints=[''.join(prop(c,v,default=1) for c,v in zip('rgb',row,strict=True))
                 for row in np.where(common,1,paint)]

    def endpoint(label,state,tint):
        d,r,w=state[:3]
        return label+local_y(d)+prop('u',r/SCALE)+'*v±.5'+prop('w',w)+tint

    definition=f'def{name}*0='+endpoint(before,start,child_tints[0])+'+'+endpoint(after,end,child_tints[1])
    # Unlike a uniform ring the angular offset addresses a particular slot in the sequence.
    phase=wrap(part.turn-1/part.count+.5)
    turn=prop('v',phase,.5) if abs(phase)>=.0005 else '*v±.5'
    label=f'{before}.{after}'+(f'.{before}' if sequence=='return' else '')
    radius=(start[1]+end[1])/2
    count=48 if not stroke else max(24,round(math.tau*radius*.84*density))
    draw='*7a' if not stroke else '*3a' if mode else ''
    parent=f'-{part.count}{name}'+origin+turn+parent_tint+'*.5d±.5='
    return definition+','+parent+label+f'*-{count}*0d±0'+draw


def serialize(center, parts, mode, density, brightness, width_scale, precision=2):
    ordered=parent_parts(parts)
    origin=position(*(center-128))
    face=next((np.asarray(p.ink) for p in parts if p.kind=='radial-face'),None)
    perimeter=1.
    for p in parts:
        if p.kind=='radial-petals' and p.shape[-1]:
            perimeter+=p.count*math.pi*(p.shape[1]+p.shape[2])
        elif p.kind in ('radial-rim','radial-accent') and 0<p.shape[1]<3.4:
            perimeter+=math.tau*p.shape[0]
        elif p.kind=='radial-chords':
            perimeter+=p.count*math.dist(p.shape[:2],p.shape[2:4])
        elif p.kind=='radial-morph' and p.shape[-1]:
            perimeter+=p.count*math.pi*(p.shape[1][1]+p.shape[2][1])
    density=min(density,3000/perimeter)
    parents=[]
    for name,(part,attached) in zip('ABCDEFGHIJKLMNOPQRSTU',ordered,strict=False):
        kind=part.kind
        if kind=='radial-morph':
            parents.append(morph_form(part,name,origin,face,mode,density,brightness,precision))
            continue
        shape,n,turn=part.shape,part.count,part.turn
        header=(f'-{n}{name}' if n>1 else name)+origin+spin(turn,n)
        ink=np.asarray(part.ink)
        if face is not None and kind not in ('radial-face','radial-rim'):
            ink=np.maximum(0,ink-face)
        gain=1
        if kind in ('radial-rim','radial-hub','radial-face','radial-accent'):
            radius,w,x,y=shape
            if not w:
                atom=disc(radius,x,y,'K')
            elif w>=3.4:
                atom=solid_ring(radius,w,x,y,width_scale)
            else:
                points=max(18,round(radius*math.tau*density))
                size=prop('u',radius/SCALE)
                atom=f'-{points}K'+position(x,y)+size+'*v±.5'
                if mode and w<1.35:
                    atom+='*3a'
                else:
                    gain=brightness
        elif kind in ('radial-ticks','radial-hand'):
            lo,hi,w=shape
            atom=radial_bar(lo,hi,w*width_scale,mode)
            for i,child in enumerate(attached):
                r,sw,x,y=child.shape
                a,b=chr(77+i*2),chr(78+i*2)
                atom+='+'+(solid_ring(r,sw,x,y,width_scale,a,b) if sw else disc(r,x,y,a))
        elif kind=='radial-petals':
            offset,a,b,w=shape
            points=64 if not w else max(22,round(math.pi*(a+b)*density))
            atom=f'-{points}K'+local_y(offset)+prop('u',a/SCALE)+'*v±.5'
            atom+=prop('w',math.acos(min(1,b/a))/math.tau)
            if not w:
                atom+='*7a'
            elif mode:
                atom+='*3a'
            else:
                gain=brightness
        else:
            x,y,x1,y1,_=shape
            points=2 if mode else max(2,round(math.hypot(x-x1,y-y1)*density))
            atom=line_points((x,y),(x1,y1),points,'K',mode)
            gain=1 if mode else brightness
        tint=ink_props(ink,gain,precision)
        # With additive blending, a positive draw mode can use its fractional part as opacity.
        if np.ptp(ink)==0 and '*-7a' not in atom:
            alpha=round(float(ink[0])*gain/255,precision)
            if 0<alpha<1:
                tint=prop('a',alpha-1)
        parents.append(header+tint+'='+atom)
    return ','.join(parents)


def geometry_svg(center,parts, round_caps):
    nodes=[]
    for i,p in enumerate(reversed(scene_parts(parts))):
        c=hex_color(p.ink)
        loc=''
        kind=p.kind
        if kind=='radial-morph':
            sequence,start,end,w=p.shape
            for j in range(p.count):
                s=progression((j+1)/p.count,sequence)
                d,a,tilt,*ink=(x+(y-x)*s for x,y in zip(start,end,strict=True))
                b=a*math.cos(math.tau*tilt)
                shade=hex_color(np.rint(ink))
                size=number if round_caps else lambda x: number(round(x,1))
                paint=f'fill="none" stroke="{shade}" stroke-width="{size(w)}"' if w else f'fill="{shade}"'
                turn=number(wrap(p.turn+j/p.count)*360)
                nodes.append(f'<ellipse cy="{size(-d)}" rx="{size(b)}" ry="{size(a)}" '
                             f'transform="rotate({turn})" {paint}/>')
            continue
        if kind in ('radial-ticks','radial-hand'):
            lo,hi,w=p.shape
            if round_caps:
                mid=(lo+hi)/2
                lo,hi=min(lo+w/2,mid),max(hi-w/2,mid)
                if hi==lo:
                    shape=f'<circle cy="{number(-mid)}" r="{number(w/2)}" fill="{c}"/>'
                else:
                    shape=f'<path d="M0 {number(-lo)}V{number(-hi)}" stroke="{c}" stroke-width="{number(w)}" stroke-linecap="round"/>'
            else:
                shape=f'<rect x="{number(-w/2)}" y="{number(-hi)}" width="{number(w)}" height="{number(hi-lo)}" fill="{c}"/>'
        elif kind=='radial-petals':
            d,a,b,w=p.shape
            shape=f'<ellipse cy="{number(-d)}" rx="{number(b)}" ry="{number(a)}"'
            shape+=f' fill="none" stroke="{c}" stroke-width="{number(w)}"/>' if w else f' fill="{c}"/>'
        elif kind=='radial-chords':
            x,y,u,v,w=p.shape
            shape=f'<path d="M{number(x)} {number(y)}L{number(u)} {number(v)}" stroke="{c}" stroke-width="{number(w)}"/>'
        else:
            r,w,x,y=p.shape
            if x or y:
                loc=f' cx="{number(x)}" cy="{number(y)}"'
            shape=f'<circle{loc} r="{number(r)}"'
            shape+=f' fill="none" stroke="{c}" stroke-width="{number(w)}"/>' if w else f' fill="{c}"/>'
        if p.count>1:
            nodes.append(f'<g id="a{i}" transform="rotate({number(p.turn*360)})">{shape}</g>')
            nodes.extend(f'<use href="#a{i}" transform="rotate({number(j*360/p.count)})"/>' for j in range(1,p.count))
        elif p.turn:
            nodes.append(f'<g transform="rotate({number(p.turn*360)})">{shape}</g>')
        else:
            nodes.append(shape)
    root=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{number(-center[0])} {number(-center[1])} 256 256">'
    return (root+''.join(nodes)+'</svg>').encode()


def vertex_count(f):
    def count(form):
        match=re.match(r'-(\d+)',form)
        return (int(match[1]) if match else 1)*math.prod(abs(int(value)) for value in form.split('*')[1:]
                                                       if re.fullmatch(r'-?\d+',value))
    total=0
    for group in f.split(','):
        parent,children=group.split('=',1)
        total+=count(parent)*sum(count(child) for child in children.split('+'))
    return total


def face_detail_errors(target, composed, regular, parents):
    face=next((parent for parent in parents if parent['kind']=='radial-face'),None)
    if face is None:
        return None
    x,y=face['center']
    yy,xx=np.ogrid[:256,:256]
    inside=np.hypot(xx+.5-x,yy+.5-y)<face['geometry'][0]-2
    paint=np.asarray(face['ink'])

    def foreground(image):
        detail=np.maximum(0,np.asarray(image).astype(np.int16)-paint)
        return np.where(inside[:,:,None],detail,0).astype(np.uint8)

    reference=features(foreground(target))
    return dict(composed=error(reference,foreground(composed)),regular=error(reference,foreground(regular)))


def fit(target,renderer,path,budget,byte_limit,decoder=None):
    if budget<1 or (plan:=detect(np.asarray(target),decoder or fit_band)) is None:
        return None,0
    center,parts=plan
    reference=features(target)
    vectors=[(f'radial-scene-{kind}',geometry_svg(center,parts,caps)) for kind,caps in (('round',True),('square',False))]
    if min(error(reference,canvas) for canvas in renderer.svg_batch([data for _,data in vectors]))>MAX_ERROR+TOLERANCE:
        return None,0
    trials=[]
    seen=set()
    for settings in ((0,.88,.74,1.),(0,.9,.74,1.,1),(1,.88,1.,1.),
                     (0,.62,1.,.95),(0,1.08,.62,1.06),(1,.7,1.,1.07)):
        f=serialize(center,parts,*settings)
        if f in seen or len(f.encode('utf-8'))>byte_limit or vertex_count(f)>4096:
            continue
        seen.add(f)
        render=renderer.render_f(f,CAMERA)
        trials.append((error(reference,render),len(f.encode('utf-8')),f,render))
        if len(trials)==budget:
            break
    eligible=[row for row in trials if row[0]<=MAX_ERROR]
    if not eligible:
        return None,len(trials)
    best=min(row[0] for row in eligible)
    ordered=sorted(eligible,key=lambda row:(row[0]>best+TOLERANCE,row[1],row[0]))
    for _,_,f,render in ordered[:3]:
        scored=compare_f(target,render,f,renderer,path,geometry=vectors)
        if scored['accepted']:
            parents=[]
            for p,attached in parent_parts(parts):
                children=2 if p.kind in ('radial-rim','radial-accent') and p.shape[1]>=3.4 else 1
                children+=sum(2 if q.shape[1] else 1 for q in attached)
                parents.append(dict(kind=p.kind,copies=p.count,phase=p.turn,geometry=list(p.shape),ink=list(p.ink),
                                    center=[float(v) for v in center],
                                    children=children,attached=[q.kind for q in attached]))
                if p.kind=='radial-morph':
                    parents[-1]['morph']=p.shape[0]
            return (f,render,parents,scored),len(trials)
    return None,len(trials)
