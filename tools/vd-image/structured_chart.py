"""Recover editable color-strip geometry without merging detected segments."""
import math

import cv2
import numpy as np

from compare import TOLERANCE, compare_f, error, features
from group_geometry import projected_svg
from scene import Camera, SIZE, document, prop

CAMERA = Camera(32, .031)
SCALE = CAMERA.vp * CAMERA.vu * SIZE/2
EDGE_TOLERANCE = 1.6
COLOR_TOLERANCE = 5


def strip_profile(pixels):
    active = (pixels.max(axis=2) > 34) & (np.ptp(pixels, axis=2) > 23)
    support = active.sum(axis=1)
    rows = np.flatnonzero(support >= max(48, .68*support.max()))
    if not len(rows):
        return None
    chunks = np.split(rows, np.flatnonzero(np.diff(rows) > 1)+1)
    rows = max(chunks, key=lambda part: (len(part), support[part].mean()))
    if not 5 <= len(rows) <= 35:
        return None
    cols = np.flatnonzero(active[rows].mean(axis=0) >= .55)
    if not len(cols) or cols[-1]-cols[0] < 64 or len(cols)/(cols[-1]-cols[0]+1) < .86:
        return None
    # Saturation identifies the strip, but its end cells may be nearly neutral.
    left,right = int(cols[0]),int(cols[-1])+1
    visible = (pixels[rows].max(axis=2)>34).mean(axis=0) >= .55
    while left>0 and visible[left-1]:
        left -= 1
    while right<SIZE and visible[right]:
        right += 1
    box = (left,right,int(rows[0]),int(rows[-1])+1)
    return box, np.median(pixels[rows[1:-1]], axis=0)


def boundaries(line, left, right):
    change = np.r_[0, np.max(np.abs(np.diff(line, axis=0)), axis=1)]
    active = np.arange(left+2, right-2)
    peak = change[active].max()
    if peak < 2:
        return [left, right]
    strength = change / peak
    ranked = []
    for count in range(4, min(22, (right-left)//5)+1):
        edges = np.linspace(left,right,count+1)[1:-1]
        columns = np.rint(edges).astype(int)
        local = strength[columns[:,None]+(-1,0,1)].max(axis=1)
        far = active[np.min(np.abs(active[:,None]-edges),axis=1) > 1.55]
        score = local.mean() - .24 * np.square(strength[far]).sum()/(count-1) - .012*max(count-15,0)
        covered = 1 - np.square(change[far]).sum()/np.square(change[active]).sum()
        ranked.append((score, covered, count))
    score,covered,count = max(ranked, default=(0,0,0))
    if score >= .47 and covered >= .58:
        return np.linspace(left,right,count+1).tolist()
    # A partially covered pixel can put one color transition on two adjacent columns.
    threshold = max(3.5, .09*peak, 3*np.median(change[active]))
    marks = active[change[active] >= threshold]
    if not len(marks):
        return [left, right]
    groups = np.split(marks,np.flatnonzero(np.diff(marks)>1)+1)
    internal = []
    for part in groups:
        # Two closely spaced changes can touch in the raster yet have separate peaks.
        valleys = []
        if len(part) >= 4:
            local = change[part]
            for i in range(1,len(part)-1):
                if local[i] == min(local[i-1:i+2]) and local[i] < .7 * min(local[:i].max(),local[i+1:].max()):
                    valleys.append(i)
        for edge in np.split(part,valleys):
            internal.append(float(np.average(edge,weights=change[edge])))
    return [left, *internal, right]


def colors_from(line, edges):
    colors = []
    for left,right in zip(edges,edges[1:]):
        center = (left+right)/2
        margin = .24*(right-left)
        low,high = math.ceil(left+margin), math.ceil(right-margin)
        sample = line[low:high] if high>low else line[min(SIZE-1,int(center)):int(center)+1]
        colors.append(np.median(sample,axis=0))
    return np.array(colors)


def ink(first, last=None, count=1):
    a = np.asarray(first)/255
    b = a if last is None else np.asarray(last)/255
    spread = (b-a)*count/(2*(count-1)) if count>1 else np.zeros(3)
    return ''.join(prop(axis, value, delta, default=1)
                   for axis,value,delta in zip('rgb',b-spread,spread))


def tile(name, width, height):
    a,b = max(width,height)/(2*SCALE),min(width,height)/(2*SCALE)
    tilt = math.acos(b/a)/math.tau
    return name+'*-4'+prop('u',math.sqrt(2)*a)+'*.125v±.5'+prop('w',tilt)+'*7a'


def ramp(name, edges, height, y, first,last):
    n = len(edges)-1
    width = (edges[-1]-edges[0])/n
    x = ((edges[0]+edges[-1])/2-128)/SCALE
    spread = width*n/(2*SCALE)
    rotation = '*.25v' if width >= height else ''
    parent = f'{name}*-{n}'+prop('x',x-spread/n,spread)+prop('y',y)+rotation
    return parent+ink(first,last,n)+'='+tile('cell',width,height)


def strip_form(edges, colors, top, bottom):
    count = len(colors)
    h,y = bottom-top,(128-(top+bottom)/2)/SCALE
    widths=np.diff(edges)
    # Only factor a run when every boundary and color survive the simplification.
    choices=[(0,[])]
    for i in range(1,count+1):
        w,c = widths[i-1],colors[i-1]
        x=((edges[i]+edges[i-1])/2-128)/SCALE
        single=tile(f's{i}',w,h)+prop('y' if w>=h else 'x', x)+ink(c)
        best=(choices[i-1][0]+len(single.encode('utf8'))+1,
              choices[i-1][1]+[(None,bool(w>=h),single)])
        for j in range(i-1):
            expected=np.linspace(edges[j],edges[i],i-j+1)
            if np.max(np.abs(expected-edges[j:i+1])) > .42:
                continue
            if np.max(np.abs(np.linspace(colors[j],colors[i-1],i-j)-colors[j:i])) > 3:
                continue
            f=ramp(f'band{j+1}',expected,h,y,colors[j],colors[i-1])
            item=(choices[j][0]+len(f.encode('utf8'))+1,choices[j][1]+[(f,None,None)])
            if item[0] < best[0]:
                best=item
        choices.append(best)
    selected=choices[-1][1]
    forms=[f for f,_,_ in selected if f]
    for wide,name in ((True,'wide'),(False,'thin')):
        parts=[piece for _,orientation,piece in selected if orientation is wide]
        if parts:
            forms.append(name+prop('y',y)+('*.25v' if wide else '')+'='+'+'.join(parts))
    return ','.join(forms)


def decorations(pixels, box):
    left,right,_,bottom=box
    mono=(np.ptp(pixels,axis=2)<18) & (pixels.max(axis=2)>24)
    depth=mono[bottom:min(bottom+4,SIZE),left-1 if left else left:min(right+2,SIZE)]
    if not depth.size:
        return '',0,False
    origin=max(0,left-1)
    runs=[]
    axis=False
    for k,row in enumerate(depth):
        if row.mean() > .74:
            ys=(128-bottom-k-.5)/SCALE
            xs=(right-128)/SCALE
            v=np.median(pixels[bottom+k,max(left,0):right][row[left-origin:right-origin]],axis=0)
            runs.append('axis=ln*-2*0u'+prop('x',xs,(right-left)/SCALE)+prop('y',ys)+'*2a'+ink(v))
            depth[k]=False
            axis=True
            break
    columns=np.flatnonzero(depth.any(axis=0))
    ticks=0
    if len(columns):
        parts=np.split(columns,np.flatnonzero(np.diff(columns)>1)+1)
        if 4 <= len(parts) <= 24 and max(map(len,parts))<=3:
            positions=np.array([part.mean()+origin+.5 for part in parts])
            expected=np.linspace(positions[0],positions[-1],len(parts))
            if np.max(np.abs(positions-expected)) <= 1:
                ticks=len(parts)
                y,x=np.nonzero(depth)
                first,last=(128-bottom-np.min(y)-.5)/SCALE,(128-bottom-np.max(y)-.5)/SCALE
                dx=(expected[-1]-expected[0])*ticks/(2*(ticks-1)*SCALE)
                bx=(expected[-1]-128)/SCALE-dx
                v=np.median(pixels[y+bottom,x+origin],axis=0)
                delta=max(1/SCALE,first-last)
                runs.append(f'ticks*-{ticks}'+prop('x',bx,dx)+'=tick*-2*0u'+
                            prop('y',first,delta)+'*2a'+ink(v))
    return ','.join(runs), ticks, axis


def measured_geometry(renderer):
    return renderer.page.evaluate('''() => {
      const tiles = [], lines = [];
      Np.forEach((_, j) => {
        const i = Np[Np.length-j-1];
        const mode = D[i][16] + D[i-D[i][2]][16];
        if (mode !== 7 && mode !== 2) return;
        const start = dvi[j], end = dvi[j+1];
        const x = [], y = [];
        for (let k=start; k<end; k+=4) {
          x.push((1+Bdv[k]/Bdv[k+3])*SW/2);
          y.push((1-Bdv[k+1]/Bdv[k+3])*SH/2);
        }
        if (mode === 7) tiles.push([Math.min(...x), Math.max(...x), Bdc.slice(start,start+3).map(c=>c*255)]);
        else lines.push([Math.max(...x)-Math.min(...x), Math.max(...y)-Math.min(...y)]);
      });
      return {tiles: tiles.sort((a,b)=>a[0]-b[0]),
              ticks: lines.filter(([x,y])=>y>x && y>.1).length,
              axis: lines.some(([x,y])=>x>y && x>.1)};
    }''')


def structural_error(rendered, edges, colors):
    if len(rendered)!=len(colors):
        return dict(count=len(rendered),edge_error=None,color_error=None,preserved=False)
    edge_error=max(abs(bound-edges[i+j]) for i,tile in enumerate(rendered)
                   for j,bound in enumerate(tile[:2]))
    color_error=float(np.max(np.abs(np.array([tile[2] for tile in rendered])-colors)))
    return dict(count=len(rendered),edge_error=edge_error,color_error=color_error,
                preserved=edge_error<=EDGE_TOLERANCE and color_error<=COLOR_TOLERANCE)


def export(target, source, output, renderer, budget):
    pixels = np.asarray(target,dtype=float)
    profile = strip_profile(pixels)
    if profile is None:
        return dict(method='structured-chart',accepted=False,partial=True,reason='No supported color strip',renders=0)
    box,line = profile
    edges = boundaries(line,*box[:2])
    if not 2 <= len(edges)-1 <= 36:
        return dict(method='structured-chart',accepted=False,partial=True,
                    reason='No supported segment boundaries',renders=0)
    colors = colors_from(line,edges)
    extra,ticks,axis = decorations(pixels,box)
    ref=features(target)
    trials=[]
    for dx,dy in ((0,0),(0,-.5),(0,.5),(-.35,0),(.35,0),(-.25,-.35))[:budget]:
        f=strip_form(np.asarray(edges)+dx,colors,box[2]+dy,box[3]+dy)
        if extra:
            f+=','+extra
        image=renderer.render_f(f,CAMERA)
        geometry=measured_geometry(renderer)
        structure=structural_error(geometry['tiles'],edges,colors)
        structure.update(ticks=geometry['ticks'],axis=geometry['axis'])
        structure['preserved'] &= geometry['ticks']==ticks and geometry['axis']==axis
        trials.append((structure,error(ref,image),len(f.encode('utf8')),f,image,projected_svg(renderer)))
    preserved=[r for r in trials if r[0]['preserved']]
    pool=preserved or trials
    best=min(r[1] for r in pool)
    structure,_,_,f,image,vectors=min((r for r in pool if r[1]<=best+TOLERANCE),
                                      key=lambda r:(r[2],r[1]))
    score=compare_f(target,image,f,renderer,source,geometry=vectors)
    outside=pixels.max(axis=2)>28
    left,right,top,bottom=box
    outside[top:bottom,left:right]=False
    visible=(np.asarray(image).max(axis=2)>24).astype(np.uint8)
    matched=cv2.dilate(visible,np.ones((3,3),np.uint8))!=0
    unresolved=int(np.count_nonzero(outside & ~matched))
    reasons=[]
    if unresolved>8:
        reasons.append('Unmodeled marks outside the color strip')
    if not structure['preserved']:
        reasons.append('Rendered geometry differs from the detected structure')
    if not score['quality_passed']:
        reasons.append('Visual threshold missed')
    partial=bool(reasons)
    gate=score.pop('accepted')
    report=dict(**score,accepted=gate and not partial,gate_passed=gate,partial=partial,
                method='structured-chart',detected_segments=len(colors),rendered_structure=structure,
                segment_edges=edges,segment_colors=colors.tolist(),ticks=ticks,axis=axis,
                unresolved_pixels=unresolved,partial_reasons=reasons,renders=len(trials),camera=CAMERA.values())
    (output/'image.f.txt').write_bytes(f.encode('utf8'))
    (output/'image.g.txt').write_text(CAMERA.g()+'\n',encoding='utf-8')
    (output/'D_Image_VD.txt').write_text(document(f,CAMERA),encoding='utf-8')
    image.save(output/'image.png')
    return report
