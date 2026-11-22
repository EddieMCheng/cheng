"""Native VD repeated-mark proposals measured from connected components."""
from dataclasses import dataclass, replace
from itertools import chain
import math

import cv2
import numpy as np

from compare import MAX_ERROR,TOLERANCE,compare_f,error,features
from circle_orbits import lattice_point_styles, layouts as circle_layouts, vectors as circle_vectors
from scene import Camera,prop
from stroke_groups import arrow_segments

CAMERA=Camera(32,.031)
SCALE=CAMERA.vp*CAMERA.vu*128


@dataclass(frozen=True)
class Mark:
    x: float
    y: float
    w: float
    h: float
    kind: str
    inner_w: float
    inner_h: float
    color: tuple


def components(pixels):
    mask=(pixels.max(axis=2)>96).astype(np.uint8)
    _,labels,stats,centers=cv2.connectedComponentsWithStats(mask)
    ids=[i for i in range(1,len(stats)) if stats[i,4]>=14]
    return labels,stats,centers,ids


def detect(image):
    pixels=np.asarray(image)
    return marks_from(pixels,*components(pixels))


def marks_from(pixels,labels,stats,centers,ids):
    if not 2<=len(ids)<=32:
        return []
    result=[]
    for i in ids:
        x,y,w,h,size=stats[i]
        if min(w,h)<4:
            return []
        mask=(labels[y:y+h,x:x+w]==i).astype(np.uint8)
        contours, hierarchy=cv2.findContours(mask,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        outside=[contour for contour,hier in zip(contours,hierarchy[0],strict=True) if hier[3]==-1]
        inside=[contour for contour,hier in zip(contours,hierarchy[0],strict=True) if hier[3]!=-1]
        area=cv2.contourArea(max(outside,key=cv2.contourArea))
        if area/(w*h) < .52:
            return []
        round_mark=.78<=w/h<=1.28 and area/max(1,(w-1)*(h-1)) < .88
        cx,cy=centers[i]+.5
        color=tuple(np.rint(np.percentile(pixels[labels==i],90,axis=0)).astype(int))
        a=b=0
        if inside:
            if len(inside)!=1:
                return []
            ix,iy,iw,ih=cv2.boundingRect(inside[0])
            if min(iw,ih)<4 or abs(ix+(iw-1)/2-(w-1)/2)>2.5 or abs(iy+(ih-1)/2-(h-1)/2)>2.5:
                return []
            a,b=iw-2,ih-2
        if round_mark:
            kind='outline-circle' if inside else 'circle'
            if not inside:
                w=h=2*math.sqrt(size/math.pi)
        else:
            kind='outline-box' if inside else 'box'
        result.append(Mark(float(cx),float(cy),float(w),float(h),kind,float(a),float(b),color))
    return result


def color_props(color):
    return ''.join(prop(ch,v/255,default=1) for ch,v in zip('rgb',color))


def children(mark, offset_x,offset_y,rotated,name,scale,mode=7):
    dx,dy=offset_x/SCALE,-offset_y/SCALE
    position=prop('x',-dy)+prop('y',dx) if rotated else prop('x',dx)+prop('y',dy)
    outline=mark.kind.startswith('outline')
    circle=mark.kind.endswith('circle')
    variants=[(mark.w,mark.h,mode,mark.color,name)]
    if outline:
        variants.insert(0,(mark.inner_w,mark.inner_h,-7,(255,255,255),name+'i'))
    forms=[]
    for width,height,mode,color,label in variants:
        width,height=width*scale,height*scale
        if circle:
            radius=(width+height)/(4*SCALE)
            shape=f'{label}*-24'+position+prop('u',radius)+'*0v±.5'
        else:
            long,short=(width,height) if rotated else (height,width)
            widen=math.sqrt(2)*long/(2*SCALE)
            tilt=math.acos(min(1,short/long))/math.tau
            shape=f'{label}*-4'+position+prop('u',widen)+'*.125v±.5'+prop('w',tilt)
        forms.append(shape+f'*{mode}a'+color_props(color))
    return '+'.join(forms)


def typical(marks):
    first=marks[0]
    med=[float(np.median(values)) for values in
         ([p.w for p in marks],[p.h for p in marks],[p.inner_w for p in marks],[p.inner_h for p in marks])]
    color=tuple(np.rint(np.median([p.color for p in marks],axis=0)).astype(int))
    return Mark(first.x,first.y,*med[:2],first.kind,*med[2:],color)


def groups_for(marks, lanes):
    # Parallel sequences with the same pitch share one repeat parent.
    groups=[]
    for lane in lanes:
        first,last=marks[lane[0]],marks[lane[-1]]
        n=len(lane)
        dx=(last.x-first.x)/(n-1) if n>1 else 0
        dy=(last.y-first.y)/(n-1) if n>1 else 0
        model=typical([marks[i] for i in lane])
        rotated=model.kind.endswith('box') and model.w>=model.h
        for group in groups:
            _,gn,gx,gy,rotation,_=group
            if gn==n and rotation==rotated and math.hypot(gx-dx,gy-dy)<=1.4:
                group[-1].append((first,model))
                break
        else:
            groups.append([first,n,dx,dy,rotated,[(first,model)]])
    return groups


def forms(groups, scale, name='row', mode=7):
    output=[]
    for i,(anchor,n,dx,dy,rotated,parts) in enumerate(groups,1):
        x=(anchor.x-128+(n/2-1)*dx)/SCALE if n>1 else (anchor.x-128)/SCALE
        y=(128-anchor.y-(n/2-1)*dy)/SCALE if n>1 else (128-anchor.y)/SCALE
        head=f'{name}{i}'+(f'*-{n}' if n>1 else '')
        head+=prop('x',x,dx*n/(2*SCALE))+prop('y',y,-dy*n/(2*SCALE))
        if rotated:
            head+='*.25v'
        prefix={'slot':'hole','frame':'rim'}.get(name,'m')
        body='+'.join(children(model,first.x-anchor.x,first.y-anchor.y,rotated,f'{prefix}{j}',scale,mode)
                      for j,(first,model) in enumerate(parts,1))
        output.append(head+'='+body)
    return ','.join(output)


def close(a,b):
    return (a.kind==b.kind and max(abs(a.w-b.w)/max(a.w,b.w),abs(a.h-b.h)/max(a.h,b.h))<=.18
            and max(abs(a.inner_w-b.inner_w),abs(a.inner_h-b.inner_h))<=4
            and max(abs(x-y) for x,y in zip(a.color,b.color))<=26)


def lane_candidates(marks):
    found=set()
    for i,a in enumerate(marks):
        for j,b in enumerate(marks):
            dx,dy=b.x-a.x,b.y-a.y
            if not close(a,b) or max(dx,dy)<7 or min(abs(dx),abs(dy))>3:
                continue
            line=[i]
            for step in range(1,10):
                nearest=min(range(len(marks)),key=lambda k:math.hypot(marks[k].x-a.x-step*dx,
                                                                      marks[k].y-a.y-step*dy))
                p=marks[nearest]
                if nearest in line or not close(a,p) or math.hypot(p.x-a.x-step*dx,p.y-a.y-step*dy)>2.4:
                    break
                line.append(nearest)
            if len(line)>=2:
                found.add(tuple(line))
    return sorted(found)


def layout(candidates, marks, axis):
    ranking=[]
    for lane in candidates:
        first,last=marks[lane[0]],marks[lane[-1]]
        horizontal=abs(first.x-last.x)>abs(first.y-last.y)
        if axis is not None and axis!=horizontal:
            continue
        ranking.append((-len(lane),lane))
    selected,claimed=[],set()
    for _,lane in sorted(ranking):
        if claimed.isdisjoint(lane):
            selected.append(lane)
            claimed.update(lane)
    if not selected:
        return None
    return selected+[(i,) for i in range(len(marks)) if i not in claimed]


def bar_stack(marks,minimum=3):
    if not minimum<=len(marks)<=6 or any(p.kind!='box' or p.w<1.9*p.h for p in marks):
        return None
    bars=sorted(marks,key=lambda p:p.y)
    if (min(np.ptp([p.x+edge*p.w/2 for p in bars]) for edge in (-1,0,1))>3 or
            np.ptp(np.diff([p.y for p in bars]))>4 or
            np.ptp([p.h for p in bars])>max(3,.15*bars[0].h)):
        return None
    return bars


def bar_form(bars,scale):
    anchor=bars[len(bars)//2]
    head='bars'+prop('x',(anchor.x-128)/SCALE)+prop('y',(128-anchor.y)/SCALE)+'*.25v='
    return head+'+'.join(children(p,p.x-anchor.x,p.y-anchor.y,True,f'b{i}',scale)
                         for i,p in enumerate(bars,1))


def flat_bar(width,height,color):
    width,height=width/SCALE,height/SCALE
    radius=math.hypot(width/2,height/4)
    phase=(math.atan2(-width/2,-height/4)/math.tau+.75)%1
    # Mode 8 skips its first vertex. The next four alternate x across the strip.
    # A y spread and the small alternating radial y component give two level edges.
    return ('bar*-5'+prop('u',radius)+prop('v',phase,1.25)+prop('y',0,-1.25*height)
            +'*8a'+color_props(color))


def spread_bars(bars, ratio):
    n=len(bars)
    colors=[p.color for p in bars]
    if max(np.ptp(colors,axis=0))>16:
        return None
    centers=np.asarray([(p.x,p.y) for p in bars])
    steps=(centers[-1]-centers[0])/(n-1)
    positions=np.arange(n)
    if np.max(abs(centers[0]+positions[:,None]*steps-centers))>3:
        return None
    widths=np.asarray([p.w for p in bars])
    span=widths.max()*ratio
    angles=np.arccos(widths/span)/math.tau
    turn_step,turn_start=np.polyfit(positions,angles,1)
    fitted_widths=span*np.cos(math.tau*(turn_start+positions*turn_step))
    if np.max(abs(widths-fitted_widths))>max(4,.06*widths.max()):
        return None
    mean=typical(bars)
    start=centers[0]+steps*(n/2-1)
    # Parent w foreshortens the flat strip along x while keeping its height.
    head=f'bars*-{n}'+prop('x',(start[0]-128)/SCALE,steps[0]*n/(2*SCALE))
    head+=prop('y',(128-start[1])/SCALE,-steps[1]*n/(2*SCALE))
    head+=prop('w',turn_start+turn_step*(n/2-1),turn_step*n/2)
    return head+'='+flat_bar(span,mean.h,mean.color)


def tapered_bars(marks):
    bars=bar_stack(marks)
    if not bars:
        return
    widths=np.diff([p.w for p in bars])
    tapered=np.all(widths>4) or np.all(widths<-4)
    kind='tapered-bars' if tapered else 'bar-stack'
    for scale,ratio in ((1,1.25),(.97,1.7),(1.03,2.4)):
        yield bar_form(bars,scale),[{'kind':kind,'copies':1,'children':len(bars)}]
        if tapered and (f:=spread_bars(bars,ratio)):
            yield f,[{'kind':kind,'copies':len(bars),'children':1}]


def framed_slots(pixels,labels,ids):
    if len(ids)!=1:
        return
    mask=labels==ids[0]
    contours,hierarchy=cv2.findContours(mask.astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None or not 3<=len(contours)<=9:
        return
    parents=hierarchy[0,:,3]
    if np.count_nonzero(parents==-1)!=1:
        return
    color=tuple(np.rint(np.percentile(pixels[mask],90,axis=0)).astype(int))
    boxes=[]
    for contour,parent in zip(contours,parents,strict=True):
        x,y,w,h=cv2.boundingRect(contour)
        if min(w,h)<10 or cv2.contourArea(contour)<.87*(w-1)*(h-1):
            return
        inset=2 if parent>=0 else 0
        boxes.append((parent,Mark(x+w/2,y+h/2,w-inset,h-inset,'box',0,0,color)))
    outer=next(mark for parent,mark in boxes if parent==-1)
    slots=[mark for parent,mark in boxes if parent>=0]
    along_x=np.ptp([p.x for p in slots])>np.ptp([p.y for p in slots])
    axis,across=('x','y') if along_x else ('y','x')
    slots.sort(key=lambda p:getattr(p,axis))
    if (np.ptp([getattr(p,across) for p in slots])>2 or
            np.ptp(np.diff([getattr(p,axis) for p in slots]))>3 or
            max(np.ptp([p.w for p in slots]),np.ptp([p.h for p in slots]))>3):
        return
    # Subtractive slots draw after the solid frame in VD's reverse F order.
    holes=groups_for(slots,[tuple(range(len(slots)))])
    border=groups_for([outer],[(0,)])
    for scale in (1,.995,1.005):
        yield (forms(holes,scale,'slot',-7)+','+forms(border,scale,'frame'),
               [{'kind':'frame-slots','copies':len(slots),'children':1},
                {'kind':'frame-border','copies':1,'children':1}])


def outlined_chevron(pixels,labels,stats,centers,ids):
    if len(ids)!=3:
        return
    tip,*panels=sorted(ids,key=lambda i:stats[i,4])
    if stats[tip,4]>.45*min(stats[i,4] for i in panels):
        return
    marks=marks_from(pixels,labels,stats,centers,sorted(panels))
    if len(marks)!=2 or not marks[0].kind.startswith('outline') or not close(*marks):
        return
    lanes=lane_candidates(marks)
    if len(lanes)!=1:
        return
    x,y,w,h,area=stats[tip]
    quarter_turn=w>h
    if quarter_turn:
        x,y,w,h=y,x,h,w
        labels=labels.T
    if not .34<=w/h<=.86 or area/(w*h)>.72:
        return
    ring=forms(groups_for(marks,lanes),1)
    tip_mask=(labels==tip).T if quarter_turn else labels==tip
    color=tuple(np.rint(np.percentile(pixels[tip_mask],90,axis=0)).astype(int))
    for inset in (.17,.2,.24):
        rows=[round(y+h*f) for f in (inset,.5,1-inset)]
        cols=[np.flatnonzero(labels[row]==tip) for row in rows]
        if any(len(col)==0 for col in cols):
            continue
        a,b,c=np.array([(col.mean()+.5,row+.5) for col,row in zip(cols,rows,strict=True)])
        if abs(a[0]-c[0])>max(3,.09*w) or abs(b[0]-(a[0]+c[0])/2)<.18*w:
            continue
        # Untrimmed path length leaves room for the stroke caps at the ends.
        thickness=area/(math.hypot(b[0]-a[0],h/2)*2)
        extent=(math.dist(a,b)+math.dist(b,c))/2+.5*thickness
        if thickness>=extent:
            continue
        if quarter_turn:
            a,b,c=a[::-1],b[::-1],c[::-1]
        yield ring+','+two_arms(a,b,c,extent,thickness,color),[
            {'kind':'repeated-motif','copies':2,'children':2},
            {'kind':'chevron','copies':2,'children':1}]


def two_arms(a,b,c,extent,thickness,color):
    upper,lower=(a+b)/2,(b+c)/2
    turns=[(.25+math.atan2(z[1]-p[1],z[0]-p[0])/math.tau)%.5 for p,z in ((a,b),(b,c))]
    delta=(turns[1]-turns[0]+.25)%.5-.25
    head='tip*-2'+prop('x',(upper[0]-128)/SCALE,(lower[0]-upper[0])/SCALE)
    head+=prop('y',(128-upper[1])/SCALE,(upper[1]-lower[1])/SCALE)+prop('v',turns[0],delta)
    arm=Mark(0,0,extent,thickness,'box',0,0,color)
    return head+'='+children(arm,0,0,True,'arm',1)


def stroke(a,b,thickness,color,name):
    x,y=(a+b)/2
    extent=math.dist(a,b)+thickness*.65
    turn=(.25+math.atan2(b[1]-a[1],b[0]-a[0])/math.tau)%.5
    head=name+prop('x',(x-128)/SCALE)+prop('y',(128-y)/SCALE)+prop('v',turn)
    return head+'='+children(Mark(0,0,extent,thickness,'box',0,0,color),0,0,True,'seg',1)


def arrow_list(pixels,labels,stats,centers,ids):
    if not 3<=len(ids)<=7:
        return
    for icon in ids:
        x,y,w,h,_=stats[icon]
        if h<46 and w<46 or min(w,h)<18:
            continue
        marks=marks_from(pixels,labels,stats,centers,[i for i in ids if i!=icon])
        bars=bar_stack(marks,minimum=2)
        if not bars:
            continue
        fitted=arrow_segments(labels[y:y+h,x:x+w]==icon)
        if fitted is None:
            continue
        tips,hinge,shaft,thickness=fitted
        offset=np.array([x+.5,y+.5])
        a,c=tips+offset
        b=hinge+offset
        shaft+=offset
        color=tuple(np.rint(np.percentile(pixels[labels==icon],90,axis=0)).astype(int))
        bars_kind={'kind':'bar-stack','copies':1,'children':len(bars)}
        arrow_kind=[{'kind':'arrow-head','copies':2,'children':1}]
        arrow_kind.extend({'kind':'arrow-shaft','copies':1,'children':1} for _ in shaft[1:])
        for scale,ratio in ((1,1.25),(.93,1.7),(1.07,2.4)):
            width=thickness*scale
            tip=two_arms(a,b,c,(math.dist(a,b)+math.dist(b,c))/2+.65*width,width,color)
            rest=[stroke(p,q,width,color,f's{i}') for i,(p,q) in enumerate(zip(shaft,shaft[1:]),1)]
            f=','.join([tip,*rest,bar_form(bars,1)])
            yield f,[*arrow_kind,bars_kind]
            if compact:=spread_bars(bars,ratio):
                yield ','.join([tip,*rest,compact]),[*arrow_kind,{'kind':'bar-stack','copies':len(bars),'children':1}]
        return


def programs(target):
    pixels=np.asarray(target)
    labels,stats,centers,ids=components(pixels)
    marks=marks_from(pixels,labels,stats,centers,ids)
    candidates=lane_candidates(marks)
    plans=[groups_for(marks,lanes) for axis in (None,True,False)
           if (lanes:=layout(candidates,marks,axis))]
    if plans:
        for scale in (1,.97,1.03):
            for groups in plans:
                yield forms(groups,scale),[{'kind':'repeated-motif','copies':n,
                         'children':sum(2 if p.kind.startswith('outline') else 1 for _,p in parts)}
                         for _,n,_,_,_,parts in groups]
    elif marks:
        yield from tapered_bars(marks)
    else:
        yield from framed_slots(pixels,labels,ids)
        yield from outlined_chevron(pixels,labels,stats,centers,ids)
    yield from arrow_list(pixels,labels,stats,centers,ids)
    yield from circle_layouts(pixels,SCALE)


def fit(target, renderer, path, budget, byte_limit, proposals=(), stroke_budget=0):
    if budget<1:
        return None, 0
    reference=None
    trials=[]
    seen=set()
    for f,metadata in chain(proposals, programs(target)):
        if f in seen:
            continue
        seen.add(f)
        if reference is None:
            reference=features(target)
        img=renderer.render_f(f,CAMERA)
        trials.append((error(reference,img),len(f.encode('utf-8')),f,img,metadata))
        if len(trials)==budget:
            break
    # Any result larger than the supplied source already fails the byte gate.
    eligible=[r for r in trials if r[0]<=MAX_ERROR and r[1]<=byte_limit]
    if not eligible:
        return None,len(trials)
    closest=min(r[0] for r in eligible)
    ordered=sorted(eligible,key=lambda r:(r[0]>closest+TOLERANCE,r[1],r[0]))
    for baseline_error,_,f,img,metadata in ordered[:3]:
        geometry=circle_vectors(metadata) if metadata[0]['kind']=='circle-orbit' else ()
        report=compare_f(target,img,f,renderer,path,geometry=geometry)
        if not report['accepted']:
            continue
        used=len(trials)
        if stroke_budget and metadata[0].get('layout')=='hex-lattice':
            styles=lattice_point_styles(np.asarray(target),metadata[0])[:stroke_budget]
            alternatives=[]
            for vs,vb in styles:
                view=replace(CAMERA,vs=vs,vb=vb)
                styled=renderer.render_f(f,view)
                delta=error(reference,styled)
                if delta<baseline_error:
                    alternatives.append((delta,vs,vb,styled))
            used+=len(styles)
            for _,vs,vb,styled in sorted(alternatives,key=lambda row:row[0]):
                styled_report=compare_f(target,styled,f,renderer,path,geometry=geometry)
                if styled_report['accepted']:
                    styled_report['point_style']={'VS':vs,'VB':vb}
                    return (f,styled,metadata,styled_report),used
        return (f,img,metadata,report),used
    return None,len(trials)
