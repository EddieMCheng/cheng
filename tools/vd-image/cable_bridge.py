"""Recover editable cable fans, piers and decks from front-facing bridge artwork."""
from dataclasses import dataclass
import math

import cv2
import numpy as np

from circle_orbits import sample
from compare import MAX_ERROR, TOLERANCE, compare_f, error, features, hex_color
from scene import Camera, number, prop

CAMERA=Camera(32,.031)
SCALE=CAMERA.vp*CAMERA.vu*128
PITCHES=np.arange(2.55,11.05,.05)
OFFSETS=np.arange(0,120,.25)
SECTIONS=np.linspace(.43,.92,44)


@dataclass(frozen=True)
class Slab:
    bounds: tuple
    ink: tuple


@dataclass(frozen=True)
class Tower:
    bounds: tuple
    anchor: tuple
    ink: tuple
    cable: tuple
    left: tuple
    right: tuple


@dataclass(frozen=True)
class Bridge:
    deck: Slab
    towers: tuple
    water: Slab | None
    moon: tuple | None


def runs(values):
    cut=np.flatnonzero(np.diff(np.r_[False,values,False]))
    return zip(cut[::2],cut[1::2],strict=True)


def paint(pixels):
    return tuple(int(v) for v in np.median(pixels.reshape(-1,3),axis=0).round())


def deck_candidates(pixels,light):
    horizontal=cv2.morphologyEx(light,cv2.MORPH_OPEN,np.ones((1,111),np.uint8))
    rows=horizontal.sum(axis=1)>=126
    rows[:80]=rows[191:]=False
    for a,b in runs(rows):
        if not 3<=b-a<=22:
            continue
        spans=[np.flatnonzero(row) for row in horizontal[a:b]]
        left=round(np.median([xx[0] for xx in spans]))
        right=round(np.median([xx[-1]+1 for xx in spans]))
        if right-left>=128:
            yield Slab((left,int(a),right,int(b)),paint(pixels[a:b,left+3:right-3]))


def fan_profile(field,x,y,level,direction):
    vertical=y+SECTIONS*(level-y)
    horizontal=x+direction*OFFSETS[:,None]*SECTIONS
    points=np.stack((horizontal,np.broadcast_to(vertical,horizontal.shape)),axis=-1)
    # Median across the middle half of the cable suppresses crossings from other towers.
    return np.median(sample(field,points),axis=1)


def fit_fan(profile,extent):
    # Each peak must have separate dark shoulders at the landing pitch.
    lengths=np.arange(1,21)
    lattice=PITCHES[:,None]*lengths
    peak=np.interp(lattice,OFFSETS,profile)
    shoulders=np.interp(lattice-PITCHES[:,None]/2,OFFSETS,profile)
    far=np.interp(lattice+PITCHES[:,None]/2,OFFSETS,profile)
    contrast=peak-(shoulders+far)/2
    active=(peak>.19)&(contrast>.055)&(lattice<=extent+1)&(lattice+PITCHES[:,None]/2<=OFFSETS[-1])
    # The shaft can mask the innermost cable. Every later slot must be present.
    active[:,0]|=(PITCHES<5.4)&(peak[:,0]>.20)
    count=np.cumprod(active,axis=1).sum(axis=1)
    weights=np.where(active,contrast,0)
    quality=np.cumsum(weights,axis=1)[np.arange(len(count)),np.maximum(0,count-1)]
    score=np.where(count>=4,quality+.10*count,-1)
    index=int(score.argmax())
    if count[index]<4:
        return None
    return int(count[index]),float(PITCHES[index]),float(score[index])


def find_tower(pixels,field,deck,box):
    left,top,width,height,_=map(int,box)
    x=left+width/2
    dx,deck_y,right,_=deck.bounds
    if not 3<=width<=16 or not 33<=deck_y-top<=145 or not top+height>deck_y+12 or not dx<x<right:
        return None
    # Below the deck, the cable fans cannot widen the apparent shaft.
    shaft=pixels[deck.bounds[3]+2:top+height-2,left:left+width].max(axis=2)
    core=np.flatnonzero(np.median(shaft,axis=0)>.55*shaft.max()) if shaft.size else np.array([],int)
    if len(core)>=3:
        left,width=left+int(core[0]),int(core[-1]-core[0]+1)
        x=left+width/2
    # The cable junction can sit just above the tower's rectangular silhouette.
    best=None
    for y in np.arange(top-2.5,top+3,.5):
        level=deck_y+.65
        sides=[fit_fan(fan_profile(field,x,y,level,d),distance)
               for d,distance in ((-1,x-dx),(1,right-x))]
        if None in sides:
            continue
        score=sum(side[2] for side in sides)
        if best is None or score>best[0]:
            best=score,float(y),sides
    if best is None:
        return None
    _,y,sides=best
    bands=tuple((n,pitch) for n,pitch,_ in sides)
    support=[]
    for direction,(n,pitch) in zip((-1,1),bands,strict=True):
        endpoints=np.arange(2,n+1)*pitch*direction
        t=np.linspace(.52,.9,20)
        xs=np.clip(np.rint(x+endpoints[:,None]*t-.5).astype(int),0,255)
        ys=np.clip(np.rint(y+(deck_y+.65-y)*t-.5).astype(int),0,255)
        support.extend(pixels[ys,xs].reshape(-1,3))
    samples=np.asarray(support)
    bright=samples.max(axis=1)
    cable=paint(samples[bright>=np.quantile(bright,.88)])
    coat=paint(pixels[top+7:deck_y-3,left:left+width])
    return Tower((left,top,left+width,top+height),(x,y),coat,cable,*bands)


def backdrop(pixels,deck,towers,peak):
    gray=pixels.max(axis=2)
    _,_,stats,_=cv2.connectedComponentsWithStats((gray>max(23,.15*peak)).astype(np.uint8))
    bottom=max(t.bounds[3] for t in towers)
    sky=deck.bounds[1]-14
    water,moon=None,None
    for a,b,w,h,area in stats[1:]:
        if b>=bottom-1 and w>=100 and 8<=h<=65 and area>.68*w*h:
            inset=max(4,w//8)
            water=Slab((int(a+inset/2),int(b),int(a+w-inset/2),int(b+h)),
                       paint(pixels[b+2:b+h-2,a+inset:a+w-inset]))
        elif b+h<=sky and 11<=w<=64 and .88<=w/h<=1.13 and .69<=area/(w*h)<=.88:
            moon=(float(a+w/2),float(b+h/2),float((area/math.pi)**.5),
                  paint(pixels[b+h//3:b+2*h//3,a+w//3:a+2*w//3]))
    return water,moon


def detect(pixels):
    gray=pixels.max(axis=2)
    peak=float(gray.max())
    if peak<75:
        return None
    light=(gray>max(32,.31*peak)).astype(np.uint8)
    vertical=cv2.morphologyEx(light,cv2.MORPH_OPEN,np.ones((29,3),np.uint8))
    _,_,boxes,_=cv2.connectedComponentsWithStats(vertical)
    field=cv2.GaussianBlur((gray/peak).astype(np.float32),(0,0),.57)
    for deck in deck_candidates(pixels,light):
        towers=[t for box in boxes[1:] if (t:=find_tower(pixels,field,deck,box))]
        if 1<=len(towers)<=3:
            x0,y0,x1,_=deck.bounds
            shaft_count=sum(3<=w<=16 and x0<x+w/2<x1 and 33<=y0-y<=145 and y+h>y0+12
                            for x,y,w,h,_ in boxes[1:])
            # Do not qualify an image by explaining only a subset of the visible piers.
            if shaft_count!=len(towers):
                continue
            water,moon=backdrop(pixels,deck,towers,peak)
            return Bridge(deck,tuple(sorted(towers,key=lambda t:t.anchor[0])),water,moon)
    return None


def position(x,y):
    return prop('x',(x-128)/SCALE)+prop('y',(128-y)/SCALE)


def tint(ink,precision):
    levels=[round(v/255,precision) for v in ink]
    if max(levels)==min(levels) and 0<levels[0]<1:
        return prop('a',levels[0]-1)
    return ''.join(prop(c,v,default=1) for c,v in zip('rgb',levels,strict=True))


def slab(name,slab,precision):
    x0,y0,x1,y1=slab.bounds
    w,h=x1-x0,y1-y0
    horizontal=w>=h
    count=h if horizontal else w
    half=(w if horizontal else h)/(2*SCALE)
    # One one-pixel line per row or column gives a flat fill in the shared G camera.
    x=(x0+x1)/2+(-.5 if not horizontal else 0)
    y=(y0+y1)/2+(-.5 if horizontal else 0)
    if horizontal:
        header=prop('x',(x-128)/SCALE)+prop('y',(128-y)/SCALE,-count/(2*SCALE))
    else:
        header=prop('x',(x-128)/SCALE,count/(2*SCALE))+prop('y',(128-y)/SCALE)
    wire=prop('x' if horizontal else 'y',half,2*half)
    return f'-{count}{name}'+header+tint(slab.ink,precision)+'=-2Z'+wire+'*2a'


def pylon_row(towers,precision):
    boxes=np.array([t.bounds for t in towers])
    widths,heights=(boxes[:,2:]-boxes[:,:2]).T
    centers=(boxes[:,:2]+boxes[:,2:])/2
    count=len(towers)
    values=np.column_stack((centers,heights))
    changes=(values[-1]-values[0])/(count-1)
    offsets=values-(values[0]+np.arange(count)[:,None]*changes)
    inks=[t.ink for t in towers]
    if abs(offsets).max()>3 or np.ptp(widths)>2 or np.max(np.ptp(inks,axis=0))>15:
        return None
    ref=heights.mean()
    spans=values[0]+changes*(count/2-1)
    where=(prop('x',(spans[0]-128)/SCALE,changes[0]*count/(2*SCALE))+
           prop('y',(128-spans[1])/SCALE,-changes[1]*count/(2*SCALE))+
           prop('u',spans[2]/ref,changes[2]*count/(2*ref),default=1))
    tilt=math.acos(widths.mean()/ref)/math.tau
    child='-4Z'+prop('u',math.sqrt(2)*ref/(2*SCALE))+'*.125v±.5'+prop('w',tilt)+'*7a'
    return f'-{count}S'+where+tint(inks[0],precision)+'='+child


def serialize(bridge,precision,compact=False,sky=True):
    defs=['A*0y±1']
    names={}
    groups=[]

    def endpoint(ratio):
        key=number(-ratio)
        if key=='0':
            return 'A'
        if key not in names:
            name='BCDEFGHIJKLMNOP'[len(names)]
            defs.append(name+'*0y±1*0x±'+key)
            names[key]=name
        return names[key]

    if bridge.water:
        groups.append(slab('R',bridge.water,precision))
    if bridge.moon and sky:
        x,y,r,ink=bridge.moon
        groups.append('Y'+position(x,y)+tint(ink,precision)+'=-40Z'+prop('u',r/SCALE)+'*v±.5*7a')
    groups.append(slab('Q',bridge.deck,precision))
    shared_piers=pylon_row(bridge.towers,precision) if compact and len(bridge.towers)>1 else None
    if shared_piers:
        groups.append(shared_piers)
    for i,tower in enumerate(bridge.towers):
        x,y=tower.anchor
        rise=bridge.deck.bounds[1]+1-y
        if not shared_piers:
            groups.append(slab(chr(83+i),Slab(tower.bounds,tower.ink),precision))
        left,p=tower.left
        right,q=tower.right
        base=position(x,y)+prop('u',rise/SCALE,default=1)+tint(tower.cable,precision)
        n=left+right+1
        if left==right and (abs(p-q)<.29 or compact):
            radius=(left*p+right*q)/2
            ref=endpoint(radius/rise)
            half=n/(n-1)
            group=f'-{n}{chr(86+i)}'+base+prop('d',1-half,half)
            groups.append(group+'=A.'+ref+'*-2*0d±0*2a')
            continue
        left_id=endpoint(-left*p/rise)
        right_id=endpoint(right*q/rise)
        if abs(p-q)<.52 or left==right:
            half=n/(2*(n-1))
            d=prop('d',1-half,half)
            chain=f'{left_id}.{right_id}' if abs(p-q)<.29 or left!=right else f'{left_id}.A.{right_id}'
            groups.append(f'-{n}{chr(86+i)}'+base+d+'='+chain+'*-2*0d±0*2a')
        else:
            name=chr(86+i)
            for count,ref,suffix in ((left,left_id,'L'),(right,right_id,'R')):
                groups.append(f'{name}{suffix}*-{count}'+base+'*.5d±.5=A.'+ref+'*-2*0d±0*2a')
    return ','.join(['Lib*0='+'+'.join(defs),*groups[::-1]])


def vector(bridge,shared=False,short=False):
    def fmt(value):
        return number(round(value,1 if short else 2))

    def color(ink):
        if short:
            return '#'+''.join(f'{round(v/17):x}' for v in ink)
        return hex_color(ink)

    nodes=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">']
    if bridge.moon:
        x,y,r,ink=bridge.moon
        nodes.append(f'<circle cx="{fmt(x)}" cy="{fmt(y)}" r="{fmt(r)}" fill="{color(ink)}"/>')
    if bridge.water:
        slab_=bridge.water
        a,b,c,d=slab_.bounds
        nodes.append(f'<path fill="{color(slab_.ink)}" d="M{a} {b}H{c}V{d}H{a}z"/>')
    patterns={}
    cables={}
    slabs={}
    for tower in bridge.towers:
        x,y=tower.anchor
        bottom=bridge.deck.bounds[1]+1
        stroke=color(tower.cable)
        for direction,(count,pitch) in zip((-1,1),(tower.left,tower.right),strict=True):
            if shared:
                if count not in patterns:
                    shape=''.join(f'M0 0L{i} 1' for i in range(1,count+1))
                    patterns[count]=f'<path id="c{count}" d="{shape}" vector-effect="non-scaling-stroke"/>'
                use=f'<use href="#c{count}" transform="translate({fmt(x)} {fmt(y)}) scale({fmt(direction*pitch)} {fmt(bottom-y)})"/>'
                cables.setdefault(stroke,[]).append(use)
            else:
                path=''.join(f'M{fmt(x)} {fmt(y)}L{fmt(x+direction*i*pitch)} {bottom}' for i in range(1,count+1))
                cables.setdefault(stroke,[]).append(path)
    if patterns:
        nodes.append('<defs>'+''.join(patterns.values())+'</defs>')
    for stroke,parts in cables.items():
        joined=''.join(parts)
        nodes.append(f'<g fill="none" stroke="{stroke}">{joined}</g>' if shared else
                     f'<path fill="none" stroke="{stroke}" d="{joined}"/>')
    for piece in (bridge.deck,*bridge.towers):
        a,b,c,d=piece.bounds
        slabs.setdefault(color(piece.ink),[]).append(f'M{a} {b}H{c}V{d}H{a}z')
    for fill,parts in slabs.items():
        nodes.append(f'<path fill="{fill}" d="{"".join(parts)}"/>')
    return (''.join(nodes)+'</svg>').encode()


def fit(target,renderer,path,budget):
    if budget<1 or (bridge:=detect(np.asarray(target))) is None:
        return None,0
    geometry=[('bridge-lines',vector(bridge)),('bridge-shared',vector(bridge,True,True))]
    reference=features(target)
    candidates=[]
    seen=set()
    for precision,compact,sky in ((1,True,True),(2,False,True),(1,True,False)):
        f=serialize(bridge,precision,compact,sky)
        if f in seen:
            continue
        seen.add(f)
        render=renderer.render_f(f,CAMERA)
        candidates.append((error(reference,render),len(f.encode('utf-8')),f,render))
        if len(candidates)==budget:
            break
    best=min(row[0] for row in candidates)
    ordered=sorted(candidates,key=lambda row:(row[0]>min(best+TOLERANCE,MAX_ERROR),row[1],row[0]))
    result=None
    for _,_,f,render in ordered:
        quality=compare_f(target,render,f,renderer,path,geometry=geometry)
        parents=[dict(kind='bridge-deck',bounds=bridge.deck.bounds,copies=1,children=1)]
        parents.extend(dict(kind='bridge-cables',anchor=t.anchor,pier=t.bounds,
                            fan_counts=[t.left[0],t.right[0]],pitch=[t.left[1],t.right[1]],
                            copies=t.left[0]+t.right[0],children=1) for t in bridge.towers)
        if result is None or quality['accepted']:
            result=f,render,parents,quality
        if quality['accepted']:
            break
    return result,len(candidates)
