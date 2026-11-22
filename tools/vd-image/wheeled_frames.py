"""Measure wheel pairs and the connected frame graph of isolated raster objects."""
from collections import deque
from dataclasses import dataclass
import math

import cv2
import numpy as np
from PIL import Image

from circle_orbits import sample
from stroke_groups import thin

FRAME_DISTANCE = .042


@dataclass
class Part:
    raster: Image.Image
    original: np.ndarray
    origin: np.ndarray
    pad: np.ndarray
    ratio: np.ndarray
    rims: tuple
    paint: np.ndarray

    def screen(self, point):
        return self.origin + (np.asarray(point)-self.pad)/self.ratio

    @property
    def center(self):
        return self.screen(np.mean([r[:2] for r in self.rims],axis=0))

    @property
    def span(self):
        return math.dist(*(self.screen(r[:2]) for r in self.rims))


def measure_rims(crop):
    gray = cv2.cvtColor(crop,cv2.COLOR_RGB2GRAY)
    blurred = cv2.GaussianBlur(gray,(3,3),.7)
    found = cv2.HoughCircles(blurred,cv2.HOUGH_GRADIENT,1,43,param1=55,param2=15,minRadius=13,maxRadius=49)
    if found is None:
        return None
    angles = np.linspace(0,math.tau,100,endpoint=False)
    vx,vy = np.cos(angles),np.sin(angles)
    options = []
    for px,py,radius in found[0]:
        for width in (7,6,4,4):
            rays = np.linspace(radius-width,radius+width,2*width+1)[:,None]
            points = np.stack((px+rays*vx,py+rays*vy),axis=-1)
            brightness = sample(gray,points)
            peak = brightness.max(axis=0)
            weight = np.maximum(0,brightness.astype(float)-.78*peak)
            chosen = (rays*weight).sum(axis=0)/np.maximum(weight.sum(axis=0),1)
            keep = (peak>34)&(abs(chosen-radius)<width-.45)
            if keep.mean()<.72:
                break
            x,y = px+chosen[keep]*vx[keep],py+chosen[keep]*vy[keep]
            a,b,c = np.linalg.lstsq(np.c_[2*x,2*y,np.ones(len(x))],x*x+y*y,rcond=None)[0]
            px,py,radius = float(a),float(b),float(math.sqrt(max(0,c+a*a+b*b)))
        else:
            points = np.stack((px+radius*vx,py+radius*vy),axis=-1)[None,:]
            ink = sample(crop,points)[0]
            color = np.median(ink[ink.max(axis=1)>=np.quantile(ink.max(axis=1),.63)],axis=0)
            options.append((float(keep.mean()),(px,py,radius),color))
    if len(options)<2:
        return None
    a,b = sorted(options,key=lambda option:-option[0])[:2]
    one,two = sorted((a[1],b[1]))
    if two[0]-one[0] <= one[2]+two[2] or abs(one[1]-two[1])>25:
        return None
    return (one,two),(a[2]+b[2])*.5


def partition(image):
    rgb = np.asarray(image.convert('RGB'))
    foreground = rgb.max(axis=2)>30
    _,labels,stats,_ = cv2.connectedComponentsWithStats(foreground.astype('uint8'), connectivity=8)
    boxes = sorted((box[:4].tolist()+[i] for i,box in enumerate(stats) if i and box[4]>100),
                   key=lambda v:v[0])
    if not 3<=len(boxes)<=8:
        return ()
    parts = []
    for x,y,w,h,label in boxes:
        if not (w >= 24 and h >= 18):
            return ()
        cut = np.where((labels==label)[...,None],rgb,0).astype('uint8')
        size = tuple(round(dim*188/max(w,h)) for dim in (w,h))
        pad = tuple((256-n)//2 for n in size)
        raster = Image.new('RGB',(256,256))
        raster.paste(Image.fromarray(cut[y:y+h,x:x+w]).resize(size,Image.Resampling.BILINEAR),pad)
        measured = measure_rims(np.asarray(raster))
        if measured is None:
            return ()
        rims, color = measured
        parts.append(Part(raster,cut,np.array((x,y)),np.array(pad),np.array(size)/[w,h],rims,color))
    return tuple(parts)


def frame_mask(image,paint):
    rgb = image.astype(np.float32)
    shade = paint/paint.sum()
    distance = np.linalg.norm(rgb/np.maximum(1,rgb.sum(axis=2,keepdims=True))-shade,axis=2)
    return ((rgb.max(axis=2)>=36)&(distance>=FRAME_DISTANCE)).astype('uint8')


def agreement(reference, part):
    k = part.span/reference.span
    anchor = part.center-k*reference.center + (k-1)*.5
    matrix = np.array([[k,0,anchor[0]],[0,k,anchor[1]]],dtype=float)
    ref = cv2.warpAffine(frame_mask(reference.original,reference.paint),matrix,(256,256),flags=cv2.INTER_NEAREST)
    actual = frame_mask(part.original,part.paint)
    if min(ref.sum(),actual.sum())<16:
        return 1.0
    kernel = np.ones((3,3), np.uint8)
    extra = (ref & (1-cv2.dilate(actual,kernel))).sum()
    missing = (actual & (1-cv2.dilate(ref,kernel))).sum()
    return float((extra+missing)/(ref.sum()+actual.sum()))


def edge(a, b):
    return (a,b) if a < b else (b,a)


def pixel_graph(mask):
    pixels = {(int(x), int(y)) for y,x in np.argwhere(mask)}
    graph = {p: [] for p in sorted(pixels)}
    for x,y in graph:
        for dx,dy in ((0,1),(1,-1),(1,0),(1,1)):
            b = (x+dx,y+dy)
            if b not in pixels or (dx and dy and ((x+dx,y) in pixels or (x,y+dy) in pixels)):
                continue
            graph[x,y].append(b)
            graph[b].append((x,y))
    return graph


def polylines(graph):
    unseen = {edge(a,b) for a, neighbors in graph.items() for b in neighbors}
    ends = deque(node for node in graph if len(graph[node]) != 2)
    while unseen:
        if ends:
            start = ends.popleft()
        else:
            start = min(unseen)[0]
        for node in graph[start]:
            if edge(start, node) not in unseen:
                continue
            a,b = start,node
            points = [a,b]
            unseen.remove(edge(a,b))
            while len(graph[b]) == 2 and b != start:
                follow = next(n for n in graph[b] if n != a)
                if edge(b, follow) not in unseen:
                    break
                unseen.remove(edge(b, follow))
                a,b = b,follow
                points.append(b)
            if len(points) >= 3:
                yield np.array(points, np.float32) + .5


def simplify_graph(mask, epsilon, junction):
    vertices = []
    edges = set()

    def index(point):
        for i, node in enumerate(vertices):
            if math.dist(point, node) <= junction:
                return i
        vertices.append(tuple(map(float, point)))
        return len(vertices)-1

    for line in polylines(pixel_graph(mask)):
        simple = cv2.approxPolyDP(line, epsilon, False).reshape(-1,2)
        path = [index(point) for point in simple]
        edges.update(edge(a,b) for a,b in zip(path,path[1:]) if a!=b)
    if junction > 2.4:
        prune_collinear(vertices, edges, epsilon)
    return tuple(vertices), edges


def prune_collinear(vertices, edges, tolerance):
    while True:
        removed = False
        neighbors = {i:[] for i in range(len(vertices))}
        for a,b in edges:
            neighbors[a].append(b)
            neighbors[b].append(a)
        for mid, ends in neighbors.items():
            if len(ends) != 2:
                continue
            a,b = ends
            start, finish, point = (np.array(vertices[i]) for i in (a,b,mid))
            segment = finish-start
            t = np.dot(point-start,segment)/np.dot(segment,segment)
            if 0<t<1 and np.linalg.norm(point-start-t*segment) <= tolerance:
                edges.difference_update((edge(a,mid),edge(mid,b)))
                edges.add(edge(a,b))
                removed = True
                break
        if not removed:
            return


def path_cover(edges, vertices):
    """Cover each scaffold edge, revisiting a short connection at branches."""
    if not edges:
        return ()
    graph = {i:set() for i in range(len(vertices))}
    for a,b in edges:
        graph[a].add(b)
        graph[b].add(a)
    unused = set(edges)
    paths = []
    while unused:
        incident = {i for segment in unused for i in segment}
        start = min(incident,key=lambda i: (len(graph[i])%2==0, len(graph[i]), i))
        path = [start]
        while unused:
            current = path[-1]
            todo = [n for n in graph[current] if edge(current,n) in unused]
            if todo:
                following = min(todo,key=lambda n: (len(graph[n])==1, math.dist(vertices[current], vertices[n]),n))
                unused.remove(edge(current,following))
                path.append(following)
                continue
            queue = deque([(current,)])
            visited = {current}
            found = None
            while queue and found is None:
                route = queue.popleft()
                for n in sorted(graph[route[-1]]-visited):
                    if any(edge(n,m) in unused for m in graph[n]):
                        found = route[1:]+(n,)
                        break
                    visited.add(n)
                    queue.append(route+(n,))
            if found is None:
                break
            path.extend(found)
        if len(path)>1:
            paths.append(tuple(path))
    return tuple(paths)


def frame(part, tolerance):
    pixels = np.asarray(part.raster)
    mask = frame_mask(pixels,part.paint)
    clean = cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    vertices, edges = simplify_graph(thin(clean),tolerance,4.6)
    used = sorted({i for pair in edges for i in pair})
    if not 4 <= len(used) <= 23 or np.ptp([vertices[i][0] for i in used]) < 60:
        return None
    rename = {i:j for j,i in enumerate(used)}
    vertices = [vertices[i] for i in used]
    paths = path_cover({edge(rename[a],rename[b]) for a,b in edges},vertices)
    if len(paths)>4:
        return None
    paint = pixels[mask.astype(bool)]
    paint = np.median(paint[paint.max(axis=1)>=np.quantile(paint.max(axis=1),.78)],axis=0)
    return vertices, paths, paint
